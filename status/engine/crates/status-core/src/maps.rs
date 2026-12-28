//! Maps of what stands on the floors, seen from above (src/render/mat_maps.js, layers 2-5 and 8-10): heights, and how much of the light from above the things keep from the floor.
//! Same bytes as from the JavaScript over there (test: src/core/test/maps.mjs).
use crate::{
    js::{hypot, round},
    read,
};
use std::f64::consts::PI;

pub const W: usize = 768;
pub const H: usize = 512;
/// everything that stands outside; 0-11 = levels
pub const SITE: usize = 12;
/// places in the plan (m) of the maps of the storeys and of the one for outside: x, y, width, depth
const PLACES: [[f64; 4]; 2] = [[-3.0, -4.0, 76.8, 51.2], [-125.0, -145.0, 320.0, 320.0]];

/// A model from above: heights over its plan (N x N), shade that it throws (K x K, `margin` metres wider on every side)
#[derive(Default)]
struct Model {
    heights: Vec<f32>,
    shade: Vec<u8>,
    size: [f64; 2],
    margin: f64,
}
/// One thing: model, x, y, rotation (rad, counter-clockwise), scale, half width, half depth, height above the floor, 1 = heights | 2 = shade
pub type Thing = [f64; 9];

/// Triangles of a model, y up
#[derive(Default)]
pub struct Mesh {
    points: Vec<f32>,
    index: Vec<u32>,
}
pub struct Maps {
    places: [[f64; 4]; 2],
    mesh: Mesh,
    models: Vec<Model>,
    layers: Vec<Vec<u8>>,
    free: Vec<f32>,
}
impl Default for Maps {
    fn default() -> Self {
        Self { places: PLACES, mesh: Mesh::default(), models: vec![], layers: vec![], free: vec![] }
    }
}
/// texels that a turned rectangle touches: x0 .. x1, y0 .. y1
fn texels(x: f64, y: f64, (c, s): (f64, f64), w: f64, d: f64, f: &[f64; 4], sx: f64, sy: f64) -> [i32; 4] {
    let (ex, ey) = (c.abs() * w + s.abs() * d, s.abs() * w + c.abs() * d);
    let lo = |v: f64| v.floor().max(0.0) as i32;
    let hi = |v: f64, n: usize| v.floor().min(n as f64 - 1.0) as i32;
    [lo((x - ex - f[0]) * sx), hi((x + ex - f[0]) * sx, W), lo((y - ey - f[1]) * sy), hi((y + ey - f[1]) * sy, H)]
}
impl Maps {
    fn model(&mut self, i: usize) -> &mut Model {
        if self.models.len() <= i {
            self.models.resize_with(i + 1, Model::default);
        }
        &mut self.models[i]
    }
    fn layer(&mut self, l: usize) -> &mut Vec<u8> {
        if self.layers.len() <= l {
            self.layers.resize(l + 1, vec![]);
        }
        self.layers[l].resize(W * H * 4, 0);
        &mut self.layers[l]
    }
    /// noise of the pipeline (64 x 64) into the free channel of the layer for outside
    pub fn tile(&mut self, tile: &[u8]) {
        self.layer(5).iter_mut().skip(3).step_by(4).enumerate().for_each(|(k, v)| *v = tile[(k / W & 63) * 64 + (k % W & 63)]);
    }
    /// Both maps of a level. Returns the numbers of the layers, and whether there is anything higher than the floor
    pub fn paint(&mut self, level: usize, things: &[Thing], walls: &[[f64; 4]]) -> (usize, usize, bool) {
        let (lh, ls, ch, cs) = if level == SITE { (5, 5, 0, 1) } else { (2 + (level >> 2), 8 + (level >> 2), level & 3, level & 3) };
        self.layer(lh);
        self.layer(ls);
        self.shade(level, things, walls, ls, cs);
        (lh, ls, self.heights(level, things, lh, ch))
    }
    fn heights(&mut self, level: usize, things: &[Thing], layer: usize, channel: usize) -> bool {
        let f = &self.places[(level == SITE) as usize];
        let (sx, sy) = (W as f64 / f[2], H as f64 / f[3]);
        let a = &mut self.layers[layer];
        a.iter_mut().skip(channel).step_by(4).for_each(|v| *v = 0);
        let mut any = false;
        for &[m, x, y, rot, k, hw, hd, base, what] in things {
            let Some(m) = self.models.get(m as usize).filter(|m| !m.heights.is_empty() && what as u32 & 1 != 0) else { continue };
            let n = (m.heights.len() as f64).sqrt();
            let (c, s) = (rot.cos(), rot.sin());
            let [x0, x1, y0, y1] = texels(x, y, (c, s), hw, hd, f, sx, sy);
            for j in y0..=y1 {
                for i in x0..=x1 {
                    let (dx, dy) = ((i as f64 + 0.5) / sx + f[0] - x, (j as f64 + 0.5) / sy + f[1] - y);
                    let (u, v) = (((dx * c + dy * s) / hw + 1.0) * 0.5 * n, ((dy * c - dx * s) / hd + 1.0) * 0.5 * n);
                    if u < 0.0 || v < 0.0 || u >= n || v >= n {
                        continue;
                    }
                    let h = m.heights[v as usize * n as usize + u as usize] as f64;
                    if h <= 0.0 {
                        continue;
                    }
                    let h = round((base + h * k) * 100.0).min(255.0);
                    let o = &mut a[(j as usize * W + i as usize) * 4 + channel];
                    if h > *o as f64 {
                        (*o, any) = (h as u8, true);
                    }
                }
            }
        }
        any
    }
    fn shade(&mut self, level: usize, things: &[Thing], walls: &[[f64; 4]], layer: usize, channel: usize) {
        let f = &self.places[(level == SITE) as usize];
        let (sx, sy) = (W as f64 / f[2], H as f64 / f[3]);
        self.free.clear();
        self.free.resize(W * H, 1.0);
        let mut near: Vec<[f64; 5]> = vec![];
        for &[m, x, y, rot, scale, hw, hd, _, what] in things {
            let Some(m) = self.models.get(m as usize).filter(|m| !m.shade.is_empty() && what as u32 & 2 != 0) else { continue };
            let k = (m.shade.len() as f64).sqrt();
            let ([mx, mz], r) = (m.size, m.margin * scale);
            // walls that its shade can reach, with the side that the thing is on
            near.clear();
            let reach = hypot(&[hw, hd]) + m.margin * scale;
            for &[ax, ay, bx, by] in walls {
                let (ux, uy) = (bx - ax, by - ay);
                let t = (((x - ax) * ux + (y - ay) * uy) / (ux * ux + uy * uy).max(1e-9)).clamp(0.0, 1.0);
                if hypot(&[ax + ux * t - x, ay + uy * t - y]) < reach {
                    near.push([ax, ay, ux, uy, (x - ax) * uy - (y - ay) * ux]);
                }
            }
            let ((c, s), w, d) = ((rot.cos(), rot.sin()), hw + r, hd + r);
            let (bx, by) = (mx + m.margin, mz + m.margin);
            let (ku, kv, edge, n) = (k / (2.0 * bx), k / (2.0 * by), k - 1.001, k as usize);
            let [x0, x1, y0, y1] = texels(x, y, (c, s), w, d, f, sx, sy);
            for j in y0..=y1 {
                let py = (j as f64 + 0.5) / sy + f[1];
                let dy = py - y;
                let (us, vc) = (dy * s, dy * c);
                for i in x0..=x1 {
                    let px = (i as f64 + 0.5) / sx + f[0];
                    let dx = px - x;
                    let (u, v) = (dx * c + us, vc - dx * s);
                    let (au, av) = (u.abs(), v.abs());
                    if au >= w || av >= d {
                        continue;
                    }
                    // the plan is stretched, the margin is not
                    let uu = (if au <= hw { au * mx / hw } else { mx + (au - hw) / scale }).copysign(u);
                    let vv = (if av <= hd { av * mz / hd } else { mz + (av - hd) / scale }).copysign(v);
                    let (gu, gv) = (((uu + bx) * ku - 0.5).max(0.0).min(edge), ((vv + by) * kv - 0.5).max(0.0).min(edge));
                    let (iu, iv) = (gu as usize, gv as usize);
                    let (fu, fv) = (gu - iu as f64, gv - iv as f64);
                    let q = |o: usize| m.shade[iv * n + iu + o] as f64;
                    let s = (q(0) * (1.0 - fu) + q(1) * fu) * (1.0 - fv) + (q(n) * (1.0 - fu) + q(n + 1) * fu) * fv;
                    if s < 1.0 {
                        continue;
                    }
                    // seen from the middle of the thing the point lies behind a wall
                    if near.iter().any(|&[ax, ay, bx, by, p]| {
                        let r = (px - ax) * by - (py - ay) * bx;
                        p * r < 0.0 && (dx * (ay - y) - dy * (ax - x)) * (dx * (ay + by - y) - dy * (ax + bx - x)) < 0.0
                    }) {
                        continue;
                    }
                    let o = &mut self.free[j as usize * W + i as usize];
                    *o = (*o as f64 * (1.0 - s / 255.0)) as f32;
                }
            }
        }
        for (a, o) in self.layers[layer].iter_mut().skip(channel).step_by(4).zip(&self.free) {
            *a = round((1.0 - *o as f64) * 255.0) as u8;
        }
    }
}

impl Mesh {
    pub fn add(&mut self, points: &[f32], index: impl Iterator<Item = u32>) {
        let first = self.points.len() as u32 / 3;
        self.points.extend_from_slice(points);
        self.index.extend(index.map(|i| i + first));
    }
    fn triangles(&self) -> impl Iterator<Item = [[f64; 3]; 3]> + '_ {
        let at = |i: u32| std::array::from_fn(|c| self.points[i as usize * 3 + c] as f64);
        self.index.chunks_exact(3).map(move |t| [at(t[0]), at(t[1]), at(t[2])])
    }
    /// Parasols, floor lamps and small trees stand on a pole, wall units and pictures on nothing: the ground below them stays open. Height above which the parts do not count for the stamp
    /// (infinite: it stands on its full plan)
    fn canopy(&self, top: f64, hx: f64, hz: f64) -> f64 {
        if top < 1.2 {
            return f64::INFINITY;
        }
        let h = if top < 1.9 { 0.9 } else { 1.4 };
        let (mut lo, mut hi) = ([1e9f64; 2], [-1e9f64; 2]); // extent of the cut at this height
        for t in self.triangles() {
            for k in 0..3 {
                let (a, b) = (t[k], t[(k + 1) % 3]);
                let (ya, yb) = (a[1] - h, b[1] - h);
                if ya * yb > 0.0 || ya == yb {
                    continue;
                }
                let s = ya / (ya - yb);
                for (c, v) in [a[0] + (b[0] - a[0]) * s, a[2] + (b[2] - a[2]) * s].into_iter().enumerate() {
                    (lo[c], hi[c]) = (lo[c].min(v), hi[c].max(v));
                }
            }
        }
        let small = hi[0] < lo[0] || (hi[0] - lo[0] < 1.2 * hx && hi[1] - lo[1] < 1.2 * hz);
        if small { h } else { f64::INFINITY }
    }
    /// Greatest heights over n x n cells of the plan; triangles that lie completely above `cap` are left out. Rows grow with -Z = +y of the plan
    fn heights(&self, hx: f64, hz: f64, n: usize, cap: f64) -> Vec<f32> {
        let (mut out, fx, fz) = (vec![0f32; n * n], n as f64 / (2.0 * hx), n as f64 / (2.0 * hz));
        for t in self.triangles() {
            let [a, b, c] = t.map(|p| [(p[0] + hx) * fx, (hz - p[2]) * fz, p[1]]);
            if a[2].min(b[2]).min(c[2]) > cap {
                continue;
            }
            let mut put = |i: i32, j: i32, h: f64| {
                if i >= 0 && j >= 0 && i < n as i32 && j < n as i32 {
                    let o = &mut out[j as usize * n + i as usize];
                    if h > *o as f64 {
                        *o = h as f32;
                    }
                }
            };
            [a, b, c].into_iter().for_each(|p| put(p[0] as i32, p[1] as i32, p[2]));
            cells([a, b, c], n, 1e-3, |i, j, u, v| {
                if u >= -0.02 && v >= -0.02 && u + v <= 1.02 {
                    put(i, j, a[2] + (b[2] - a[2]) * u + (c[2] - a[2]) * v);
                }
            });
        }
        out
    }
    /// Tops and undersides (1e9: nothing there) over n x n cells of the plan; upright faces count with their whole height
    fn columns(&self, hx: f64, hz: f64, n: usize) -> (Vec<f32>, Vec<f32>) {
        let (mut top, mut low, fx, fz) = (vec![0f32; n * n], vec![1e9f32; n * n], n as f64 / (2.0 * hx), n as f64 / (2.0 * hz));
        let (last, end) = (n as i32 - 1, n as f64 + 0.01);
        let mut put = |x: f64, y: f64, h: f64| {
            if x < -0.01 || y < -0.01 || x > end || y > end {
                return;
            }
            let k = (y as i32).clamp(0, last) as usize * n + (x as i32).clamp(0, last) as usize;
            if h > top[k] as f64 {
                top[k] = h as f32;
            }
            if h < low[k] as f64 {
                low[k] = h as f32;
            }
        };
        for t in self.triangles() {
            let p = t.map(|p| [(p[0] + hx) * fx, (hz - p[2]) * fz, p[1]]);
            for k in 0..3 {
                let (a, b) = (p[k], p[(k + 1) % 3]);
                let steps = ((b[0] - a[0]).abs().max((b[1] - a[1]).abs()) * 1.3).ceil().max(1.0);
                for i in 0..=steps as i32 {
                    let t = i as f64 / steps;
                    put(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t);
                }
            }
            let [a, b, c] = p;
            cells(p, n, 0.5, |i, j, u, v| {
                if u >= 0.0 && v >= 0.0 && u + v <= 1.0 {
                    put(i as f64 + 0.5, j as f64 + 0.5, a[2] + (b[2] - a[2]) * u + (c[2] - a[2]) * v);
                }
            });
        }
        (top, low)
    }
}
/// cells in the box around a triangle with the weights of their middle, unless its (double) area is smaller than `least`
fn cells([a, b, c]: [[f64; 3]; 3], n: usize, least: f64, mut f: impl FnMut(i32, i32, f64, f64)) {
    let d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]);
    if d.abs() < least {
        return;
    }
    let range = |k: usize| (a[k].min(b[k]).min(c[k]).floor().max(0.0) as i32, a[k].max(b[k]).max(c[k]).floor().min(n as f64 - 1.0) as i32);
    let ((x0, x1), (y0, y1)) = (range(0), range(1));
    for j in y0..=y1 {
        for i in x0..=x1 {
            let (x, y) = (i as f64 + 0.5, j as f64 + 0.5);
            f(i, j, ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / d, ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / d);
        }
    }
}

/// Share (0-255) of the light of an even ceiling or sky that a thing keeps from the floor below and around it: k x k points over its plan + `m` metres on every side. For each point 16
/// directions are followed over the columns of the thing (`top`, `low`: n x n); a column from b to t at distance r covers the light between the heights b^2 / (b^2 + r^2) and
/// t^2 / (t^2 + r^2), in steps of 1/32 of the cosine-weighted sky, so that nothing counts twice
pub fn shade_stamp(top: &[f32], low: &[f32], hx: f64, hz: f64, m: f64, density: f64, k: usize) -> Vec<u8> {
    const A: usize = 16;
    let n = (top.len() as f64).sqrt() as usize;
    let (x1, z1, cx, cz) = (hx + m, hz + m, 2.0 * hx / n as f64, 2.0 * hz / n as f64);
    let st = cx.min(cz).max(hx.max(hz) / 24.0);
    let ways: Vec<(f64, f64)> = (0..A).map(|a| (a as f64 + 0.5) * 2.0 * PI / A as f64).map(|a| (a.cos(), a.sin())).collect();
    let bits = |q: f64| if q >= 32.0 { !0u32 } else { (1u32 << q as u32) - 1 };
    let cell = |v: f64| (v as i32).clamp(0, n as i32 - 1) as usize;
    let mut out = vec![0u8; k * k];
    for j in 0..k {
        for i in 0..k {
            let (x, y) = (((i as f64 + 0.5) / k as f64 * 2.0 - 1.0) * x1, ((j as f64 + 0.5) / k as f64 * 2.0 - 1.0) * z1);
            let away = hypot(&[(x.abs() - hx).max(0.0), (y.abs() - hz).max(0.0)]) / m;
            if away >= 1.0 {
                continue;
            }
            let mut sum = 0;
            for &(dx, dy) in &ways {
                // part of the ray that runs over the plan
                let (tx1, tx2, ty1, ty2) = ((-hx - x) / dx, (hx - x) / dx, (-hz - y) / dy, (hz - y) / dy);
                let (r0, r1) = (tx1.min(tx2).max(ty1.min(ty2)).max(0.0), tx1.max(tx2).min(ty1.max(ty2)));
                if r1 <= r0 {
                    continue;
                }
                let (mut covered, mut r, end) = (0u32, r0 + st * 0.5, r1 + st * 0.5);
                while r < end {
                    let c = cell((y + dy * r + hz) / cz) * n + cell((x + dx * r + hx) / cx);
                    let t = top[c] as f64;
                    if t > 0.02 {
                        let (b, ri, ro) = ((low[c] as f64).max(0.0), (r - st * 0.5).max(0.0), r + st * 0.5);
                        let (q1, q0) = (round(32.0 * t * t / (t * t + ri * ri)), round(32.0 * b * b / (b * b + ro * ro)));
                        if q1 > q0 {
                            covered |= bits(q1) & !bits(q0);
                        }
                        if covered == !0 {
                            break;
                        }
                    }
                    r += st;
                }
                sum += covered.count_ones();
            }
            let mut s = sum as f64 / (A * 32) as f64;
            let at = |v: f64| (v as i32).min(n as i32 - 1) as usize;
            if away == 0.0 && low[at((y + hz) / cz) * n + at((x + hx) / cx)] < 0.04 {
                s = s.min(0.5); // stands on the floor: nobody sees the dark below it, and it must not leak out from there
            }
            let w = ((1.0 - away) / 0.5).clamp(0.0, 1.0);
            out[j * k + i] = round(s * w * w * (3.0 - 2.0 * w) * 255.0 * density) as u8;
        }
    }
    out
}

// ---- for JavaScript
#[no_mangle]
pub extern "C" fn maps_new() -> *mut Maps {
    Box::into_raw(Box::default())
}
/// Where the maps lie: 0 = storeys, 1 = outside
/// # Safety
/// `s` comes from `maps_new`
#[no_mangle]
pub unsafe extern "C" fn maps_place(s: *mut Maps, which: usize, x: f64, y: f64, w: f64, d: f64) {
    (*s).places[which] = [x, y, w, d];
}
/// Adds triangles to the mesh of the next model; index of 2 or 4 bytes
/// # Safety
/// All functions here: `s` comes from `maps_new`, other addresses from `room`
#[no_mangle]
pub unsafe extern "C" fn maps_mesh(s: *mut Maps, points: *const f32, n: usize, index: *const u8, n_index: usize, bytes: usize) {
    let (mesh, points) = (&mut (*s).mesh, read(points, n));
    if bytes == 2 {
        mesh.add(points, read(index as *const u16, n_index).iter().map(|&i| i as u32));
    } else {
        mesh.add(points, read(index as *const u32, n_index).iter().copied());
    }
}
/// Model `i` from that mesh: half width and depth of its plan, height; what: 1 = heights (32 x 32), 2 = shade (32 x 32, reaches `margin` metres farther than the plan)
#[no_mangle]
#[allow(clippy::too_many_arguments)]
pub unsafe extern "C" fn maps_model(s: *mut Maps, i: usize, hx: f64, hz: f64, top: f64, margin: f64, density: f64, what: u32) {
    let mesh = std::mem::take(&mut (*s).mesh);
    let heights = if what & 1 != 0 { mesh.heights(hx, hz, 32, mesh.canopy(top, hx, hz)) } else { vec![] };
    let shade = if what & 2 != 0 {
        let (tops, low) = mesh.columns(hx, hz, 28);
        shade_stamp(&tops, &low, hx, hz, margin, density, 32)
    } else {
        vec![]
    };
    *(*s).model(i) = Model { heights, shade, size: [hx, hz], margin };
}
/// 64 x 64 noise for the free channel of layer 5
#[no_mangle]
pub unsafe extern "C" fn maps_tile(s: *mut Maps, tile: *const u8) {
    (*s).tile(read(tile, 4096))
}
/// Result: layer of the heights | layer of the shade << 8 | 1 << 16 if there is anything
#[no_mangle]
pub unsafe extern "C" fn maps_paint(s: *mut Maps, level: usize, things: *const Thing, n: usize, walls: *const [f64; 4], n_walls: usize) -> u32 {
    let (a, b, any) = (*s).paint(level, read(things, n), read(walls, n_walls));
    a as u32 | (b as u32) << 8 | (any as u32) << 16
}
/// 768 x 512 RGBA
#[no_mangle]
pub unsafe extern "C" fn maps_layer(s: *mut Maps, layer: usize) -> *const u8 {
    (*s).layer(layer).as_ptr()
}
/// for tests: 32 x 32 heights (f32) or shade (u8) of a model
#[no_mangle]
pub unsafe extern "C" fn maps_stamp(s: *mut Maps, i: usize, shade: bool) -> *const u8 {
    let m = (*s).model(i);
    if shade { m.shade.as_ptr() } else { m.heights.as_ptr() as *const u8 }
}
