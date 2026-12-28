//! Lamp maps of the ceilings: addCeiling, addLamp and uploadCeilings of src/render/mat_light.js, same bytes (test: src/core/test/ceil.mjs). What a floor emits downwards in knits, 80 x 50 m or more seen from below.
use crate::{js::round, read};
const W: usize = 512;
const H: usize = 320;

pub struct Floor {
    /// corner in the plan and size of a texel, metres
    place: [f64; 3],
    light: Vec<[f32; 3]>,
    height: f64,
    weight: f64,
    /// all mip levels one behind the other, RGB9E5
    packed: Vec<u32>,
}
impl Floor {
    fn new() -> Self {
        Self { place: [-4.0, -4.0, 80.0 / W as f64], light: vec![[0.0; 3]; W * H], height: 0.0, weight: 0.0, packed: Vec::new() }
    }
    fn at([x0, y0, texel]: [f64; 3], x: f64, y: f64) -> Option<usize> {
        let (i, j) = (((x - x0) / texel).floor(), ((y - y0) / texel).floor());
        (i >= 0.0 && j >= 0.0 && i < W as f64 && j < H as f64).then(|| j as usize * W + i as usize)
    }
    /// luminous faces, three.js coordinates of the floor; only those that look down count
    pub fn triangles(&mut self, corners: impl Iterator<Item = [[f64; 3]; 3]>, rgb: [f64; 3]) {
        let texel = self.place[2];
        for [a, b, c] in corners {
            let sub = |p: [f64; 3]| [p[0] - a[0], p[1] - a[1], p[2] - a[2]];
            let (u, v) = (sub(b), sub(c));
            let n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
            let area = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt() * 0.5;
            if area < 1e-7 {
                continue;
            }
            let down = -n[1] / (2.0 * area);
            if down < 0.15 {
                continue;
            }
            // stratified points on the triangle
            let g = (area / (texel * texel * 0.06)).sqrt().ceil().max(1.0).min(28.0);
            let w = area * down / (texel * texel) / (g * g);
            for k in 0..g as usize {
                let r1 = ((k as f64 + 0.5) / g).sqrt();
                for l in 0..g as usize {
                    let r2 = (l as f64 + 0.5) / g;
                    let on = |c: usize| a[c] + u[c] * r1 * (1.0 - r2) + v[c] * r1 * r2;
                    if let Some(o) = Self::at(self.place, on(0), -on(2)) {
                        self.light[o].iter_mut().zip(rgb).for_each(|(s, q)| *s = (*s as f64 + q * w) as f32);
                    }
                }
            }
            self.height += a[1] * area;
            self.weight += area;
        }
    }
    /// single luminaire: rgb = downward flux / pi (knits m²), negative removes it again
    pub fn lamp(&mut self, x: f64, y: f64, h: f64, rgb: [f64; 3]) {
        let [x0, y0, texel] = self.place;
        let (u, v, w) = ((x - x0) / texel - 0.5, (y - y0) / texel - 0.5, 1.0 / (texel * texel));
        let sum = rgb[0] + rgb[1] + rgb[2];
        let (a, sign) = (rgb[0].abs() + rgb[1].abs() + rgb[2].abs(), if sum > 0.0 { 1.0 } else if sum < 0.0 { -1.0 } else { 0.0 });
        for j in -1..=2 {
            for i in -1..=2 {
                let (s, t) = (u.floor() + i as f64, v.floor() + j as f64);
                if s < 0.0 || t < 0.0 || s >= W as f64 || t >= H as f64 {
                    continue;
                }
                let k = (1.0 - (s - u).abs() / 2.0).max(0.0) * (1.0 - (t - v).abs() / 2.0).max(0.0) / 4.0;
                self.light[t as usize * W + s as usize].iter_mut().zip(rgb).for_each(|(o, q)| *o = (*o as f64 + q * w * k).max(0.0) as f32);
            }
        }
        self.height = (self.height + h * a * sign).max(0.0);
        self.weight = (self.weight + a * sign).max(1e-6);
    }
    /// mips as the graphics card takes them
    pub fn pack(&mut self) -> &[u32] {
        self.packed.clear();
        self.packed.extend(self.light.iter().map(|&c| rgb9e5(c)));
        let (mut from, mut w, mut h) = (Vec::new(), W, H);
        while w > 1 || h > 1 {
            let src = if from.is_empty() { &self.light } else { &from };
            let (w2, h2) = ((w / 2).max(1), (h / 2).max(1));
            let mut to = Vec::with_capacity(w2 * h2);
            for y in 0..h2 {
                let (a, b) = ((2 * y).min(h - 1) * w, (2 * y + 1).min(h - 1) * w);
                for x in 0..w2 {
                    let (l, r) = ((2 * x).min(w - 1), (2 * x + 1).min(w - 1));
                    let (p, q, s, t) = (src[a + l], src[a + r], src[b + l], src[b + r]);
                    to.push(std::array::from_fn(|c| ((p[c] as f64 + q[c] as f64 + s[c] as f64 + t[c] as f64) / 4.0) as f32));
                }
            }
            self.packed.extend(to.iter().map(|&c| rgb9e5(c)));
            (from, w, h) = (to, w2, h2);
        }
        &self.packed
    }
    /// light of the lamps inside a room: sum over its texels, knits m²
    pub fn room(&self, poly: &[[f64; 2]]) -> [f64; 3] {
        let (texel, mut lo, mut hi) = (self.place[2], [f64::INFINITY; 2], [f64::NEG_INFINITY; 2]);
        for p in poly {
            (0..2).for_each(|c| (lo[c], hi[c]) = (lo[c].min(p[c]), hi[c].max(p[c])));
        }
        let (mut s, mut y) = ([0f64; 3], lo[1]);
        while y < hi[1] {
            let mut x = lo[0];
            while x < hi[0] {
                if let Some(c) = Self::at(self.place, x, y).map(|o| self.light[o]).filter(|c| c[0] > 0.0 && inside(poly, x, y)) {
                    (0..3).for_each(|k| s[k] += c[k] as f64 * texel * texel);
                }
                x += texel;
            }
            y += texel;
        }
        s
    }
}
/// inPoly() of mat_light.js
pub fn inside(p: &[[f64; 2]], x: f64, y: f64) -> bool {
    let mut b = p[p.len() - 1];
    p.iter().fold(false, |c, &a| {
        let hit = (a[1] > y) != (b[1] > y) && x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0];
        b = a;
        c != hit
    })
}
/// shared exponent, 9 bits per channel
fn rgb9e5(c: [f32; 3]) -> u32 {
    let c = c.map(f64::from);
    let m = c[0].max(c[1]).max(c[2]);
    if !(m > 1e-6) {
        return 0;
    }
    // floor(log2(m)) from the bits of the number
    let mut e = (((m.to_bits() >> 52) as i32 - 1023).max(-16) + 16) as u32;
    let power = |e: i32| f64::from_bits(((e + 1023) as u64) << 52);
    let mut d = power(e as i32 - 24);
    if (m / d + 0.5).floor() == 512.0 {
        d *= 2.0;
        e += 1;
    }
    let [r, g, b] = c.map(|x| round(x / d) as i32 as u32);
    e << 27 | b << 18 | g << 9 | r
}

#[no_mangle]
pub extern "C" fn ceil_new() -> *mut Floor {
    Box::into_raw(Box::new(Floor::new()))
}
/// # Safety
/// `f` comes from `ceil_new` and is not used again
#[no_mangle]
pub unsafe extern "C" fn ceil_free(f: *mut Floor) {
    drop(Box::from_raw(f))
}
/// corner of the map in the plan and size of a texel (metres), before anything lies in it
/// # Safety
/// `f` comes from `ceil_new`
#[no_mangle]
pub unsafe extern "C" fn ceil_place(f: *mut Floor, x: f64, y: f64, texel: f64) {
    (*f).place = [x, y, texel];
}
/// index null: three corners after each other
/// # Safety
/// `f` comes from `ceil_new`, addresses and lengths are right
#[no_mangle]
pub unsafe extern "C" fn ceil_faces(f: *mut Floor, points: *const [f32; 3], n: usize, index: *const u32, n_index: usize, r: f64, g: f64, b: f64) {
    let (p, i) = (read(points, n), read(index, n_index));
    let at = |k: usize| p[if i.is_empty() { k } else { i[k] as usize }].map(f64::from);
    let count = if i.is_empty() { n } else { n_index } / 3;
    (*f).triangles((0..count).map(|t| [at(t * 3), at(t * 3 + 1), at(t * 3 + 2)]), [r, g, b]);
}
/// lamps: x, y, height, r, g, b
/// # Safety
/// `f` comes from `ceil_new`
#[no_mangle]
pub unsafe extern "C" fn ceil_lamps(f: *mut Floor, lamps: *const [f64; 6], n: usize) {
    read(lamps, n).iter().for_each(|&[x, y, h, r, g, b]| (*f).lamp(x, y, h, [r, g, b]));
}
/// address of the mips; `mean` = mean height of the lamps
/// # Safety
/// `f` comes from `ceil_new`
#[no_mangle]
pub unsafe extern "C" fn ceil_pack(f: *mut Floor, mean: *mut f64) -> *const u32 {
    *mean = (*f).height / (*f).weight;
    (*f).pack().as_ptr()
}
/// # Safety
/// `f` comes from `ceil_new`, `poly` has n corners
#[no_mangle]
pub unsafe extern "C" fn ceil_room(f: *const Floor, poly: *const [f64; 2], n: usize, sum: *mut [f64; 3]) {
    *sum = (*f).room(read(poly, n));
}
