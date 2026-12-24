//! Tileable RGBA8 noise of the material system (layers 0, 6 and 7 of `uMapArr`, `uMacroTex`).
use crate::js::{clamped, round, Lcg};
use std::f64::consts::PI;

/// Gradient noise with period `p`: unit gradients on the corners of p x p squares
struct Lattice {
    p: usize,
    weight: f64,
    g: Vec<[f64; 2]>,
}
fn octaves(r: &mut Lcg, list: &[(usize, f64)]) -> Vec<Lattice> {
    let gradient = |r: &mut Lcg| { let a = r.next() * PI * 2.0; [a.cos() as f32 as f64, a.sin() as f32 as f64] };
    list.iter().map(|&(p, weight)| Lattice { p, weight, g: (0..p * p).map(|_| gradient(r)).collect() }).collect()
}
#[inline(always)]
fn smooth(t: f64) -> f64 {
    t * t * t * (t * (t * 6.0 - 15.0) + 10.0)
}
impl Lattice {
    #[inline(always)]
    fn at(&self, x: f64, y: f64) -> f64 {
        let (x, y) = (x * self.p as f64, y * self.p as f64);
        let (x0, y0) = (x.floor(), y.floor());
        let (fx, fy) = (x - x0, y - y0);
        let wrap = |v: f64| (v as i64).rem_euclid(self.p as i64) as usize;
        let (i0, i1, j0, j1) = (wrap(x0), wrap(x0 + 1.0), wrap(y0) * self.p, wrap(y0 + 1.0) * self.p);
        let d = |k: usize, fx: f64, fy: f64| self.g[k][0] * fx + self.g[k][1] * fy;
        let (u, v) = (smooth(fx), smooth(fy));
        let (a, b, c, e) = (d(j0 + i0, fx, fy), d(j0 + i1, fx - 1.0, fy), d(j1 + i0, fx, fy - 1.0), d(j1 + i1, fx - 1.0, fy - 1.0));
        (a + (b - a) * u) * (1.0 - v) + (c + (e - c) * u) * v
    }
    /// adds this octave to the row at height `y`: inside one square it is a short polynomial in x
    fn row(&self, y: f64, out: &mut [f64]) {
        let (n, p) = (out.len(), self.p);
        let y = y * p as f64;
        let (y0, fy) = (y.floor() as usize, y - y.floor());
        let (v, j0, j1) = (smooth(fy), y0 % p * p, (y0 + 1) % p * p);
        let mut i = 0;
        for c in 0..p {
            let end = ((c + 1) * n).div_ceil(p);
            let edge = |c: usize| {
                let (a, b) = (self.g[j0 + c % p], self.g[j1 + c % p]);
                (a[0] * (1.0 - v) + b[0] * v, a[1] * fy * (1.0 - v) + b[1] * (fy - 1.0) * v)
            };
            let ((m0, k0), (m1, k1)) = (edge(c), edge(c + 1));
            for (o, i) in out[i..end].iter_mut().zip(i..) {
                let fx = i as f64 / n as f64 * p as f64 - c as f64;
                let (a, b) = (m0 * fx + k0, m1 * (fx - 1.0) + k1);
                *o += (a + (b - a) * smooth(fx)) * self.weight;
            }
            i = end;
        }
    }
}

/// N x N: r broad, g finer fractal noise, b puddles (warped, evenly distributed), a cells
pub fn base(n: usize) -> Vec<u8> {
    let mut r = Lcg(90_210);
    let r = &mut r;
    let a = octaves(r, &[(3, 1.0), (6, 0.55), (12, 0.32), (24, 0.2), (48, 0.12)]);
    let b = octaves(r, &[(8, 1.0), (16, 0.6), (32, 0.4), (64, 0.28)]);
    let w = [octaves(r, &[(4, 1.0), (8, 0.5)]), octaves(r, &[(4, 1.0), (8, 0.5)])];
    let p = octaves(r, &[(4, 1.0), (9, 0.55), (18, 0.22)]);
    const C: usize = 24;
    let pts: Vec<[f64; 3]> = (0..C * C).map(|i| { let x = ((i % C) as f64 + r.next()) / C as f64; let y = ((i / C) as f64 + r.next()) / C as f64; [x, y, r.next()] }).collect();
    let mut f = [const { Vec::<f32>::new() }; 3];
    let mut px = vec![0u8; n * n * 4];
    let mut rows = vec![0.0f64; 4 * n];
    for j in 0..n {
        let y = j as f64 / n as f64;
        rows.fill(0.0);
        let (ra, rest) = rows.split_at_mut(n);
        let (rb, rest) = rest.split_at_mut(n);
        let (r1, r2) = rest.split_at_mut(n);
        for (list, row) in [(&a, &mut *ra), (&b, &mut *rb), (&w[0], &mut *r1), (&w[1], &mut *r2)] {
            list.iter().for_each(|l| l.row(y, row));
        }
        f[0].extend(ra.iter().map(|&v| v as f32));
        f[1].extend(rb.iter().map(|&v| v as f32));
        f[2].extend((0..n).map(|i| {
            let (x, y) = (i as f64 / n as f64 + r1[i] * 0.05, y + r2[i] * 0.05);
            p.iter().fold(0.0, |s, l| s + l.at(x, y) * l.weight) as f32
        }));
        // nearest of the points that are spread over 24 x 24 squares
        let cy = (y * C as f64) as usize;
        for i in 0..n {
            let x = i as f64 / n as f64;
            let cx = (x * C as f64) as usize;
            let (mut m, mut v) = (9.0, 0.0);
            for b in 0..3 {
                for a in 0..3 {
                    let q = &pts[(cy + b + C - 1) % C * C + (cx + a + C - 1) % C];
                    let (dx, dy) = (q[0] - x, q[1] - y);
                    let (dx, dy) = (dx - round(dx), dy - round(dy));
                    let d = dx * dx + dy * dy;
                    if d < m {
                        (m, v) = (d, q[2]);
                    }
                }
            }
            px[(j * n + i) * 4 + 3] = round(255.0 * (v as f32) as f64) as u8;
        }
    }
    // every value gets its rank: all grey levels are equally frequent
    let mut order: Vec<(f32, u32)> = Vec::with_capacity(n * n);
    for (c, f) in f.iter().enumerate() {
        order.clear();
        order.extend(f.iter().zip(0..).map(|(&v, i)| (v, i)));
        order.sort_unstable_by(|a, b| a.0.total_cmp(&b.0));
        let (mut rank, mut last) = (0, f32::NAN);
        for (k, &(v, i)) in order.iter().enumerate() {
            if v != last {
                (rank, last) = (k, v);
            }
            let q = rank as f64 / (n * n - 1) as f64;
            px[i as usize * 4 + c] = round(255.0 * if c == 2 { q } else { 0.5 + (q - 0.5) * 0.9 }) as u8;
        }
    }
    px
}
/// An N x N picture that repeats, resampled to w x h
pub fn resample(px: &[u8], n: usize, w: usize, h: usize) -> Vec<u8> {
    let split = |i: usize, m: usize| { let u = (i as f64 + 0.5) / m as f64 * n as f64 - 0.5 + n as f64; let x = u.floor(); (x as usize % n, (x as usize + 1) % n, u - x) };
    let cols: Vec<_> = (0..w).map(|i| split(i, w)).collect();
    let mut out = Vec::with_capacity(w * h * 4);
    for j in 0..h {
        let (r0, r1, b) = split(j, h);
        for &(c0, c1, a) in &cols {
            let at = |r: usize, c: usize, k: usize| px[(r * n + c) * 4 + k] as f64;
            out.extend((0..4).map(|k| round((at(r0, c0, k) * (1.0 - a) + at(r0, c1, k) * a) * (1.0 - b) + (at(r1, c0, k) * (1.0 - a) + at(r1, c1, k) * a) * b) as u8));
        }
    }
    out
}

/// Fine mineral structure for close-ups of stone, concrete and plaster: r tone of the grain (.5 = mean), g b slopes, a gloss of the grain (.5 = mean, 1 = open pit)
pub fn grit(w: usize, h: usize, cell: usize) -> Vec<u8> {
    let mut rnd = Lcg(271_828);
    let b7 = |v: f64| round(v * 127.0) as i8;
    let (nx, ny) = (w / cell, h / cell);
    let (sx, sy, s) = (nx as f64 / w as f64, ny as f64 / h as f64, nx + 2);
    // one grain per square, with a border that repeats the opposite side: x, y, size and four bytes
    let mut g = vec![([0f32; 3], [0i8; 4]); s * (ny + 2)];
    for j in 0..ny {
        for i in 0..nx {
            let q = rnd.next();
            let x = (i as f64 + rnd.next()) as f32;
            let y = (j as f64 + rnd.next()) as f32;
            let size = (rnd.next() * 0.3) as f32;
            // dark mica, bright quartz, the rest
            let tone = if q < 0.12 { -0.7 - rnd.next() * 0.3 } else if q < 0.28 { 0.4 + rnd.next() * 0.6 } else { (rnd.next() - 0.5) * 0.6 };
            let mut half = || b7(rnd.next() - 0.5);
            g[(j + 1) * s + i + 1] = ([x, y, size], [b7(tone), half(), half(), half()]);
        }
    }
    let shifted = |(p, q): ([f32; 3], [i8; 4]), dx: f32, dy: f32| ([p[0] + dx, p[1] + dy, p[2]], q);
    for j in 1..=ny {
        g[j * s] = shifted(g[j * s + nx], -(nx as f32), 0.0);
        g[j * s + nx + 1] = shifted(g[j * s + 1], nx as f32, 0.0);
    }
    for i in 0..s {
        g[i] = shifted(g[ny * s + i], 0.0, -(ny as f32));
        g[(ny + 1) * s + i] = shifted(g[s + i], 0.0, ny as f32);
    }
    let mut f = vec![[0i8; 4]; w * h];
    for (j, row) in f.chunks_exact_mut(w).enumerate() {
        let y = (j as f64 + 0.5) * sy;
        let r0 = y as usize * s;
        for (i, o) in row.iter_mut().enumerate() {
            let x = (i as f64 + 0.5) * sx;
            let c = r0 + x as usize;
            let mut best = (1e9, 0);
            for r in [c, c + s, c + 2 * s] {
                for k in r..r + 3 {
                    let p = &g[k].0;
                    let (dx, dy) = (p[0] as f64 - x, p[1] as f64 - y);
                    let d = dx * dx + dy * dy - p[2] as f64;
                    if d < best.0 {
                        best = (d, k);
                    }
                }
            }
            *o = g[best.1].1;
        }
    }
    // open pits
    for _ in 0..70 {
        let r = 0.9 + rnd.next() * rnd.next() * 2.6;
        let (px, py) = (rnd.next() * w as f64, rnd.next() * h as f64);
        for j in (py - r).floor() as i64..=(py + r).floor() as i64 {
            for i in (px - r).floor() as i64..=(px + r).floor() as i64 {
                let (dx, dy) = ((i as f64 + 0.5 - px) / r, (j as f64 + 0.5 - py) / r);
                if dx * dx + dy * dy <= 1.0 {
                    f[j.rem_euclid(h as i64) as usize * w + i.rem_euclid(w as i64) as usize] = [-127, b7(-dx), b7(-dy), 127];
                }
            }
        }
    }
    let mean = 127.5 - f.iter().map(|p| p[0] as i64).sum::<i64>() as f64 / (w * h) as f64;
    f.iter().flat_map(|p| [clamped(p[0] as f64 + mean), clamped(p[1] as f64 + 127.5), clamped(p[2] as f64 + 127.5), clamped(p[3] as f64 + 127.5)]).collect()
}

/// Soft undulation: slopes of a smooth random surface, / 7 around .5, so that (texel - .5) * 7 has an rms of 1; 32 waves, computed at half size
pub fn wave(w2: usize, h2: usize) -> Vec<u8> {
    let mut rnd = Lcg(141_421);
    let (w, h) = (w2 / 2, h2 / 2);
    let (lo, hi, n) = (3.0f64, 32.0f64, 32);
    let mut s = vec![[0f32; 2]; w * h];
    let mut turn = vec![[0f64; 2]; w];
    for q in 0..n {
        let f = lo * (hi / lo).powf((q as f64 + rnd.next()) / n as f64);
        let a = rnd.next() * PI;
        let (i, j) = (round(a.cos() * f * 1.5), round(a.sin() * f));
        let l = (i / 1.5).hypot(j);
        let l = if l == 0.0 { 1.0 } else { l };
        let ph = rnd.next() * 6.2832;
        let amp = (hi * 0.6 / l).powf(1.5).min(1.0);
        let (gx, gy) = (i / 1.5 / l * amp, j / l * amp);
        for (x, t) in turn.iter_mut().enumerate() {
            let a = 6.283185 * i * (x as f64 + 0.5) / w as f64;
            *t = [a.cos() as f32 as f64, a.sin() as f32 as f64];
        }
        for (y, row) in s.chunks_exact_mut(w).enumerate() {
            let a = 6.283185 * j * (y as f64 + 0.5) / h as f64 + ph;
            let (sy, cy) = (a.sin(), a.cos());
            for (o, t) in row.iter_mut().zip(&turn) {
                let v = t[0] * cy - t[1] * sy;
                *o = [(o[0] as f64 + v * gx) as f32, (o[1] as f64 + v * gy) as f32];
            }
        }
    }
    let e: f64 = s.iter().map(|v| (v[0] as f64).powi(2) + (v[1] as f64).powi(2)).sum();
    let k = 255.0 / 7.0 / (e / (w * h) as f64 / 2.0).sqrt();
    let split = |i: usize, n: usize| { let u = i as f64 / 2.0 - 0.25 + n as f64; let x = u.floor(); (x as usize % n, (x as usize + 1) % n, u - x) };
    let cols: Vec<_> = (0..w2).map(|x| split(x, w)).collect();
    let mut out = Vec::with_capacity(w2 * h2 * 4);
    for y in 0..h2 {
        let (r0, r1, b) = split(y, h);
        let (r0, r1) = (&s[r0 * w..][..w], &s[r1 * w..][..w]);
        for &(c0, c1, a) in &cols {
            let (p, q, r, t) = ((1.0 - a) * (1.0 - b), a * (1.0 - b), (1.0 - a) * b, a * b);
            let v = |c: usize| clamped(127.5 + k * (r0[c0][c] as f64 * p + r0[c1][c] as f64 * q + r1[c0][c] as f64 * r + r1[c1][c] as f64 * t));
            out.extend([v(0), v(1), 127, 127]);
        }
    }
    out
}
