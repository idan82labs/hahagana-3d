//! Where to look for light. A room gets most of it through a window, from a patch of sun on the floor or from the ceiling next to a lamp; rays that are spread evenly
//! find such small bright places by chance. The rays of the coarse maps note what they brought to the tile of the atlas they started from, and all later ones look
//! more often where that differs most from ray to ray. Every ray is weighted with how much less often than evenly its direction is chosen: the mean stays the same.
use rt_core::math::*;

/// Cells along each side of the unit square, which maps to the hemisphere evenly in projected solid angle
const SIDE: usize = 10;
const CELLS: usize = SIDE * SIDE;
/// Kinds of light that shall all become precise: low sky x 4, zenith, sun x 7, lamps
pub const KINDS: usize = 13;
/// part of the rays that stays evenly spread
const EVEN: f32 = 0.3;

#[inline]
fn cell(u: Vec2) -> usize {
    let c = |v: f32| ((v * SIDE as f32) as usize).min(SIDE - 1);
    c(u.y) * SIDE + c(u.x)
}

/// What the rays of a tile found
pub struct Learn {
    count: [f32; CELLS],
    square: Vec<[f32; KINDS]>,
    sum: [f32; KINDS],
}
impl Default for Learn {
    fn default() -> Learn {
        Learn { count: [0.0; CELLS], square: vec![[0.0; KINDS]; CELLS], sum: [0.0; KINDS] }
    }
}
impl Learn {
    /// A ray towards `u` that brought `e`, `weight` included
    #[inline]
    pub fn note(&mut self, u: Vec2, weight: f32, e: &[f32; KINDS]) {
        let i = cell(u);
        self.count[i] += 1.0;
        for ((q, s), e) in self.square[i].iter_mut().zip(&mut self.sum).zip(e) {
            *s += e;
            *q += sq(e / weight);
        }
    }
    pub fn guide(&self) -> Option<Guide> {
        let n: f32 = self.count.iter().sum();
        if n < 64.0 {
            return None;
        }
        // an error matters in relation to the light of its kind; a kind that hardly contributes to the daylight matters less
        let (day, night) = self.sum.split_at(KINDS - 1);
        let little = 0.1 * day.iter().sum::<f32>();
        // next to nothing (a lamp round many corners) counts as nothing: one over its square is no number any more
        let w: Vec<f32> = day.iter().map(|m| (m + little) / n).chain(night.iter().map(|m| m / n)).map(|m| if m > 1e-12 { 1.0 / sq(m) } else { 0.0 }).collect();
        let raw: Vec<f32> = (0..CELLS).map(|i| if self.count[i] > 0.0 { self.square[i].iter().zip(&w).map(|(q, w)| q * w).sum::<f32>() / self.count[i] } else { -1.0 }).collect();
        // the points of a tile see the same thing in slightly different directions: a cell also counts for its neighbours
        let look: Vec<f32> = (0..CELLS).map(|i| {
            let (x, y) = ((i % SIDE) as isize, (i / SIDE) as isize);
            let (mut s, mut k) = (0.0, 0.0);
            for (dx, dy, f) in [(0, 0, 4.0), (-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0)] {
                let (qx, qy) = (x + dx, y + dy);
                if (0..SIDE as isize).contains(&qx) && (0..SIDE as isize).contains(&qy) && raw[(qy * SIDE as isize + qx) as usize] >= 0.0 {
                    (s, k) = (s + f * raw[(qy * SIDE as isize + qx) as usize], k + f);
                }
            }
            if k > 0.0 { (s / k).sqrt() } else { 0.0 }
        }).collect();
        let mean = look.iter().sum::<f32>() / CELLS as f32;
        if mean <= 0.0 {
            return None;
        }
        // few rays: little trust
        let even = (EVEN + 100.0 / n).min(1.0);
        Some(Guide::new(std::array::from_fn(|i| even + (1.0 - even) * look[i] / mean)))
    }
}

/// Density of the rays over the unit square, mean 1
#[derive(Clone)]
pub struct Guide {
    pub density: [f32; CELLS],
    rows: [f32; SIDE + 1],
    cols: [[f32; SIDE + 1]; SIDE],
}
impl Guide {
    pub fn new(density: [f32; CELLS]) -> Guide {
        let sums = |v: &dyn Fn(usize) -> f32| -> [f32; SIDE + 1] {
            let mut c = [0.0; SIDE + 1];
            (0..SIDE).for_each(|i| c[i + 1] = c[i] + v(i));
            c.map(|x| x / c[SIDE])
        };
        Guide { density, rows: sums(&|j| density[j * SIDE..(j + 1) * SIDE].iter().sum()), cols: std::array::from_fn(|j| sums(&|i| density[j * SIDE + i])) }
    }
    /// Evenly distributed `u` to a point with this density, and its weight
    #[inline]
    pub fn warp(&self, u: Vec2) -> (Vec2, f32) {
        let find = |c: &[f32; SIDE + 1], v: f32| -> (usize, f32) {
            let i = (1..SIDE).find(|&i| c[i] > v).unwrap_or(SIDE) - 1;
            (i, (i as f32 + ((v - c[i]) / (c[i + 1] - c[i]).max(1e-9)).clamp(0.0, 0.9999)) / SIDE as f32)
        };
        let (j, y) = find(&self.rows, u.y);
        let (i, x) = find(&self.cols[j], u.x);
        (vec2(x, y), 1.0 / self.density[j * SIDE + i])
    }
}

/// Per tile of the atlas: one for every chart in it
#[derive(Default)]
pub struct Guides(pub Vec<Vec<(u32, Guide)>>);
impl Guides {
    #[inline]
    pub fn get(&self, tile: usize, chart: u32) -> Option<&Guide> {
        self.0.get(tile)?.iter().find(|g| g.0 == chart).map(|g| &g.1)
    }
    pub fn bytes(&self) -> Vec<u8> {
        let mut b = (self.0.len() as u32).to_le_bytes().to_vec();
        for t in &self.0 {
            b.extend((t.len() as u32).to_le_bytes());
            for (c, g) in t {
                b.extend(c.to_le_bytes());
                b.extend_from_slice(bytemuck::cast_slice(&g.density));
            }
        }
        b
    }
    pub fn read(b: &[u8]) -> Option<Guides> {
        let mut at = 0;
        let mut next = || -> Option<[u8; 4]> { at += 4; b.get(at - 4..at)?.try_into().ok() };
        let tiles = u32::from_le_bytes(next()?);
        let mut out = vec![];
        for _ in 0..tiles {
            let n = u32::from_le_bytes(next()?);
            let mut t = vec![];
            for _ in 0..n {
                let c = u32::from_le_bytes(next()?);
                let mut d = [0f32; CELLS];
                for v in &mut d {
                    *v = f32::from_le_bytes(next()?);
                }
                t.push((c, Guide::new(d)));
            }
            out.push(t);
        }
        Some(Guides(out))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use rt_core::sampler::Sampler;
    /// a small bright window on a dim wall
    fn light(u: Vec2) -> f32 {
        if u.x > 0.62 && u.x < 0.78 && u.y > 0.21 && u.y < 0.39 { 40.0 } else { 1.0 + u.x }
    }
    #[test]
    fn same_mean_less_noise() {
        let mut l = Learn::default();
        for i in 0..512 {
            let u = Sampler::sequence(1, i, 1).next_2d();
            let mut e = [0.0; KINDS];
            (e[2], e[12]) = (light(u), 0.5);
            l.note(u, 1.0, &e);
        }
        let g = l.guide().unwrap();
        let m = g.density.iter().sum::<f32>() / CELLS as f32;
        assert!((m - 1.0).abs() < 1e-4, "{m}");
        let want = 40.0 * 0.16 * 0.18 + 1.5 - (0.16 * 0.18) * 1.7;
        let run = |guided: bool, spp: u32| -> (f64, f64) {
            let v: Vec<f64> = (0..4000).map(|t| (0..spp).map(|i| { let u = Sampler::sequence(t + 9, i, 5).next_2d(); let (q, w) = if guided { g.warp(u) } else { (u, 1.0) }; (light(q) * w) as f64 }).sum::<f64>() / spp as f64).collect();
            let m = v.iter().sum::<f64>() / v.len() as f64;
            (m, (v.iter().map(|x| (x - m).powi(2)).sum::<f64>() / v.len() as f64).sqrt() / m)
        };
        let ((a, sa), (b, sb)) = (run(false, 16), run(true, 16));
        println!("{want}: evenly {a:.3} noise {sa:.3}, guided {b:.3} noise {sb:.3}");
        assert!((a / want as f64 - 1.0).abs() < 0.02 && (b / want as f64 - 1.0).abs() < 0.01 && sb < 0.45 * sa);
    }
    #[test]
    fn next_to_no_light_is_no_light() {
        let mut l = Learn::default();
        for i in 0..512 {
            let u = Sampler::sequence(1, i, 1).next_2d();
            let mut e = [0.0; KINDS];
            (e[2], e[12]) = (light(u), if u.x < 0.1 { 1e-21 } else { 0.0 });
            l.note(u, 1.0, &e);
        }
        assert!(l.guide().unwrap().density.iter().all(|d| d.is_finite() && *d > 0.0));
    }
    #[test]
    fn bytes_return_the_same_guides() {
        let g = Guide::new(std::array::from_fn(|i| 0.5 + i as f32 / 99.0));
        let a = Guides(vec![vec![], vec![(7, g.clone()), (9, g)]]);
        let b = Guides::read(&a.bytes()).unwrap();
        assert!(b.0.len() == 2 && b.get(1, 9).unwrap().density == a.get(1, 9).unwrap().density && b.get(0, 9).is_none() && Guides::read(&a.bytes()[..100]).is_none());
    }
}
