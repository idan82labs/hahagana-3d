//! Feature-guided non-local means (after Rousselle et al. 2012 / 2013). Two independent half images filter each other: the weights for one half come from
//! the other, so noise never votes for itself. Patches are compared relative to their noise level, which keeps detail that no guide image knows about –
//! above all reflections in glass. Works on any 2D grid: camera images (`film`) and lightmap atlases (own guides and a mask of valid texels).
use crate::math::*;

/// Optional knowledge about the pixels
#[derive(Clone, Copy, Default)]
pub struct Guides<'a> {
    /// difference that matters: 0.1 or so
    pub albedo: Option<&'a [Vec3]>,
    pub normal: Option<&'a [Vec3]>,
    /// positions; compared by their distance from the other pixel's tangent plane (needs `normal`), in units of `tolerance` (metres per pixel)
    pub position: Option<(&'a [Vec3], &'a [f32])>,
    /// texels that carry data; the others are ignored and returned unchanged
    pub valid: Option<&'a [bool]>,
}
#[derive(Clone, Copy, Debug)]
pub struct Settings {
    /// search window (2 radius + 1)²
    pub radius: usize,
    /// patch (2 patch + 1)²
    pub patch: usize,
    /// strength: tolerated difference in standard deviations of the noise
    pub k: f32,
    /// a second pass takes its weights from the result of the first
    pub passes: u32,
}
impl Default for Settings {
    fn default() -> Self {
        Settings { radius: 7, patch: 3, k: 0.7, passes: 2 }
    }
}

/// `halves`: means of two independent sample sets; `variance`: variance of the luminance of the mean of both
pub fn denoise(w: usize, h: usize, halves: [&[Vec3]; 2], variance: &[f32], g: &Guides, s: &Settings) -> Vec<Vec3> {
    let n = w * h;
    assert!(halves[0].len() == n && halves[1].len() == n && variance.len() == n);
    let all: Vec<Vec3> = halves[0].iter().zip(halves[1]).map(|(&a, &b)| (a + b) * 0.5).collect();
    // noise of a half image, smoothed: sample variances are noisy themselves
    let var = blur(w, h, &variance.iter().map(|v| if v.is_finite() { 2.0 * v } else { 0.0 }).collect::<Vec<_>>(), 1);
    let floor = { let m = all.iter().map(|&c| luminance(c) as f64).sum::<f64>() / n.max(1) as f64; (m * m * 1e-6) as f32 + 1e-20 };
    let a = filter(w, h, halves[0], halves[1], &var, floor, g, s);
    let b = filter(w, h, halves[1], halves[0], &var, floor, g, s);
    let one: Vec<Vec3> = a.iter().zip(&b).map(|(&a, &b)| (a + b) * 0.5).collect();
    let mut out = one;
    for _ in 1..s.passes {
        // what is left of the noise after the previous pass
        let rest: Vec<f32> = a.iter().zip(&b).zip(&var).map(|((&a, &b), &v)| (0.25 * sq(luminance(a) - luminance(b))).min(v)).collect();
        let rest = blur(w, h, &rest, 2);
        let rest: Vec<f32> = rest.iter().zip(&var).map(|(r, v)| r + 0.02 * v).collect();
        out = filter(w, h, &all, &out, &rest, floor, g, s);
    }
    if let Some(v) = g.valid {
        for i in 0..n {
            if !v[i] {
                out[i] = all[i];
            }
        }
    }
    out
}

/// 3 x 3 or 5 x 5 box blur, edges clamped
fn blur(w: usize, h: usize, x: &[f32], r: usize) -> Vec<f32> {
    let mut o = vec![0f32; w * h];
    crate::par::rows(&mut o, w, |y, row| {
        for (i, v) in row.iter_mut().enumerate() {
            let (mut s, mut n) = (0.0, 0.0);
            for yy in y.saturating_sub(r)..=(y + r).min(h - 1) {
                for xx in i.saturating_sub(r)..=(i + r).min(w - 1) {
                    s += x[yy * w + xx];
                    n += 1.0;
                }
            }
            *v = s / n;
        }
    });
    o
}

/// Weighted means of `data`; weights from patches of `guide`, whose luminance variance is `var`
#[allow(clippy::too_many_arguments)]
fn filter(w: usize, h: usize, data: &[Vec3], guide: &[Vec3], var: &[f32], floor: f32, g: &Guides, s: &Settings) -> Vec<Vec3> {
    let mut out = vec![Vec3::ZERO; w * h];
    const BAND: usize = 32;
    let (r, pr) = (s.radius as isize, s.patch as isize);
    // planes: the inner loops run over plain f32 slices and vectorise
    let plane = |f: &dyn Fn(usize) -> f32| (0..w * h).map(f).collect::<Vec<f32>>();
    // compare square roots of radiance: highlights and shadows get similar weight; the variance follows by the chain rule
    let q: Vec<Vec3> = guide.iter().map(|c| vec3(c.x.max(0.0).sqrt(), c.y.max(0.0).sqrt(), c.z.max(0.0).sqrt())).collect();
    let u = [plane(&|i| q[i].x), plane(&|i| q[i].y), plane(&|i| q[i].z)];
    let v = plane(&|i| (var[i] + floor) / (4.0 * luminance(guide[i]).max(var[i].sqrt()).max(floor.sqrt())));
    let c = [plane(&|i| data[i].x), plane(&|i| data[i].y), plane(&|i| data[i].z)];
    let k2 = s.k * s.k;
    crate::par::rows(&mut out, w * BAND, |band, rows| {
        let (y0, y1) = ((band * BAND) as isize, (band * BAND + rows.len() / w) as isize);
        let bh = (y1 - y0 + 2 * pr) as usize;
        let mut d = vec![0f32; w * bh];
        let mut col = vec![0f32; w];
        let mut dist = vec![0f32; w];
        let mut acc = vec![[0f32; 4]; rows.len()];
        for dy in -r..=r {
            for dx in -r..=r {
                let (x0, x1) = (0.max(-dx) as usize, (w as isize - dx).clamp(0, w as isize) as usize);
                if x0 >= x1 {
                    continue;
                }
                // squared differences relative to the noise
                for (j, row) in d.chunks_mut(w).enumerate() {
                    let y = y0 - pr + j as isize;
                    if y < 0 || y >= h as isize || y + dy < 0 || y + dy >= h as isize {
                        row.fill(f32::NAN); // no data: does not count (see the patch sum)
                        continue;
                    }
                    let (p, o) = (y as usize * w, (y + dy) as usize * w);
                    row.fill(f32::NAN);
                    let len = x1 - x0;
                    let sl = |a: &[f32], b: usize| -> *const f32 { a[b..b + len].as_ptr() };
                    let (px, qx) = (p + x0, (o as isize + x0 as isize + dx) as usize);
                    let row = &mut row[x0..x1];
                    unsafe {
                        // bounds were checked by the slicing above
                        let (ar, ag, ab) = (sl(&u[0], px), sl(&u[1], px), sl(&u[2], px));
                        let (br, bg, bb) = (sl(&u[0], qx), sl(&u[1], qx), sl(&u[2], qx));
                        let (va, vb) = (sl(&v, px), sl(&v, qx));
                        for (i, e) in row.iter_mut().enumerate() {
                            let (p, q) = (*va.add(i), *vb.add(i));
                            let t = |a: f32, b: f32| (a - b) * (a - b);
                            let s = (t(*ar.add(i), *br.add(i)) + t(*ag.add(i), *bg.add(i)) + t(*ab.add(i), *bb.add(i))) * (1.0 / 3.0);
                            *e = (s - (p + q.min(p))) / (k2 * (p + q));
                        }
                    }
                }
                for y in y0..y1 {
                    let oy = y + dy;
                    if oy < 0 || oy >= h as isize {
                        continue;
                    }
                    // patch mean: vertical sum, then horizontal
                    let j = (y - y0) as usize;
                    let (mut rows_used, mut first) = (0f32, true);
                    for k in 0..=2 * pr as usize {
                        let line = &d[(j + k) * w..(j + k + 1) * w];
                        if line[x0].is_nan() {
                            continue;
                        }
                        rows_used += 1.0;
                        if first {
                            col[x0..x1].copy_from_slice(&line[x0..x1]);
                            first = false;
                        } else {
                            col[x0..x1].iter_mut().zip(&line[x0..x1]).for_each(|(a, b)| *a += b);
                        }
                    }
                    let pr = pr as usize;
                    let mut run: f32 = col[x0..(x0 + pr).min(x1)].iter().sum();
                    for x in x0..x1 {
                        if x + pr < x1 {
                            run += col[x + pr];
                        }
                        if x > x0 + pr {
                            run -= col[x - pr - 1];
                        }
                        let n = ((x + pr + 1).min(x1) - x.saturating_sub(pr).max(x0)) as f32;
                        dist[x] = (run / (n * rows_used)).max(0.0);
                    }
                    let (p, o) = (y as usize * w, (oy as usize * w) as isize + dx);
                    let at = |x: usize| (p + x, (o + x as isize) as usize);
                    if let Some(a) = g.albedo {
                        for x in x0..x1 {
                            let (i, k) = at(x);
                            dist[x] = dist[x].max((a[i] - a[k]).length_squared() * (1.0 / (0.06 * 0.06)));
                        }
                    }
                    if let Some(m) = g.normal {
                        for x in x0..x1 {
                            let (i, k) = at(x);
                            dist[x] = dist[x].max((m[i] - m[k]).length_squared() * (1.0 / (0.25 * 0.25)));
                        }
                        if let Some((q, tol)) = g.position {
                            for x in x0..x1 {
                                let (i, k) = at(x);
                                let e = m[i].dot(q[k] - q[i]) / tol[i];
                                dist[x] = dist[x].max(if e.is_finite() { e * e } else if q[i].is_finite() == q[k].is_finite() { 0.0 } else { 99.0 });
                            }
                        }
                    }
                    if let Some(ok) = g.valid {
                        for x in x0..x1 {
                            if !ok[at(x).1] {
                                dist[x] = 99.0;
                            }
                        }
                    }
                    let line = &mut acc[(y - y0) as usize * w..][..w];
                    for x in x0..x1 {
                        // (1 - d/8)^8, close to exp(-d), zero from d = 8 on
                        let e = (1.0 - dist[x] * 0.125).max(0.0);
                        let e = e * e;
                        let e = e * e;
                        let e = e * e;
                        let k = at(x).1;
                        let a = &mut line[x];
                        a[0] += e * c[0][k];
                        a[1] += e * c[1][k];
                        a[2] += e * c[2][k];
                        a[3] += e;
                    }
                }
            }
        }
        for (i, (o, a)) in rows.iter_mut().zip(&acc).enumerate() {
            *o = if a[3] > 0.0 { vec3(a[0], a[1], a[2]) / a[3] } else { data[y0 as usize * w + i] };
        }
    });
    out
}

/// Denoise a rendered film: surface colours are divided out first, so textures stay sharp. `eye_dirs(x, y)` = unit direction of the pixel's centre ray.
pub fn denoise_film(film: &crate::film::Film, cam: &crate::camera::Camera, s: &Settings) -> Vec<Vec3> {
    let l = film.layers();
    let (w, h) = (film.w, film.h);
    let base = |i: usize| l.albedo[i].max(Vec3::splat(0.02));
    let halves: [Vec<Vec3>; 2] = [0, 1].map(|k| {
        film.px
            .iter()
            .enumerate()
            .map(|(i, p)| {
                let odd = (p.n * 0.5).floor();
                let (s, n) = if k == 0 { (Vec3::from(p.half), odd) } else { (Vec3::from(p.sum) - Vec3::from(p.half), p.n - odd) };
                s / n.max(1.0) / base(i)
            })
            .collect()
    });
    let variance: Vec<f32> = l.variance.iter().enumerate().map(|(i, v)| v / sq(luminance(base(i)))).collect();
    let pos: Vec<Vec3> = (0..w * h).map(|i| cam.pos + cam.ray((i % w) as u32, (i / w) as u32, vec2(0.5, 0.5), vec2(0.5, 0.5)).dir * l.distance[i]).collect();
    let tol: Vec<f32> = l.distance.iter().map(|d| (d * cam.spread() * 3.0).max(0.002)).collect();
    let g = Guides { albedo: Some(&l.albedo), normal: Some(&l.normal), position: Some((&pos, &tol)), valid: None };
    let o = denoise(w, h, [&halves[0], &halves[1]], &variance, &g, s);
    o.iter().enumerate().map(|(i, &c)| c * base(i)).collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::testscene::Rng;
    /// smooth gradient, a hard edge no guide knows about and fine stripes: noise must go, the picture must stay
    #[test]
    fn removes_noise_and_keeps_edges() {
        let (w, h) = (96, 80);
        let truth: Vec<Vec3> = (0..w * h)
            .map(|i| {
                let (x, y) = (i % w, i / w);
                let v = if x > 48 { 4.0 } else { 1.0 + y as f32 * 0.02 };
                Vec3::splat(if y > 60 && (x / 4) % 2 == 0 { v * 2.0 } else { v })
            })
            .collect();
        let mut r = Rng::new(4);
        let sigma = 0.35;
        let mut noisy = || truth.iter().map(|t| *t * (1.0 + sigma * (r.f() + r.f() + r.f() + r.f() - 2.0) * 1.7320508)).collect::<Vec<_>>();
        let (a, b) = (noisy(), noisy());
        let var: Vec<f32> = truth.iter().map(|t| sq(t.x * sigma) / 2.0).collect();
        let o = denoise(w, h, [&a, &b], &var, &Guides::default(), &Settings::default());
        let rms = |x: &dyn Fn(usize) -> Vec3| ((0..w * h).map(|i| sq((x(i).x - truth[i].x) / truth[i].x)).sum::<f32>() / (w * h) as f32).sqrt();
        let (before, after) = (rms(&|i| (a[i] + b[i]) * 0.5), rms(&|i| o[i]));
        assert!((before - sigma / 2f32.sqrt()).abs() < 0.02);
        assert!(after < 0.3 * before, "{before} -> {after}");
        let flat = ((0..w * h).filter(|i| i % w > 58 && i % w < 88 && i / w > 8 && i / w < 48).map(|i| sq(o[i].x / truth[i].x - 1.0)).sum::<f32>() / (29.0 * 39.0)).sqrt();
        assert!(flat < 0.08 * before, "{flat}");
        // no bleeding across the edge
        for y in 10..50 {
            assert!((o[y * w + 46].x / truth[y * w + 46].x - 1.0).abs() < 0.2 && (o[y * w + 51].x / 4.0 - 1.0).abs() < 0.2, "row {y}: {} {}", o[y * w + 46], o[y * w + 51]);
        }
        // invalid texels neither contribute nor change
        let ok: Vec<bool> = (0..w * h).map(|i| i % w < 40).collect();
        let wild: Vec<Vec3> = a.iter().zip(&ok).map(|(c, &k)| if k { *c } else { Vec3::splat(1000.0) }).collect();
        let o = denoise(w, h, [&wild, &wild], &var, &Guides { valid: Some(&ok), ..Default::default() }, &Settings::default());
        assert!((0..w * h).all(|i| if ok[i] { o[i].x < 8.0 } else { o[i] == wild[i] }));
    }
    #[test]
    fn images_smaller_than_the_search_window() {
        for (w, h) in [(1, 1), (3, 5), (5, 1), (2, 40), (40, 2)] {
            let x = vec![vec3(1.0, 2.0, 3.0); w * h];
            let o = denoise(w, h, [&x, &x], &vec![0.1; w * h], &Guides::default(), &Settings::default());
            assert!(o.iter().all(|c| (*c - x[0]).length() < 1e-5), "{w} x {h}: {o:?}");
        }
    }
}
