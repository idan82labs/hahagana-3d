//! The same maps for pages with little memory (phones): the pixels come in strips, and the planes of a large map in several passes. A pass decodes the whole file and
//! keeps some rows only: a map of 1024 px in two passes takes about half the memory and twice the time.
use crate::{decode_some, Decoded, MEAN, SEED, UNIT};

pub struct Strips {
    d: Decoded,
    /// rows from..to are in memory, `y` is the next one
    from: usize,
    to: usize,
    y: usize,
    /// random numbers of the dither, they run on from pass to pass
    r: u32,
}
impl Strips {
    /// The pass with the rows `from`..`to`; `r`: `seed()` for the first one, afterwards `random()` of the pass before
    pub fn open(parts: &[&[u8]], from: usize, to: usize, r: u32) -> Option<Strips> {
        let d = decode_some(parts, |plane, n| &plane[from.min(n) * n..to.min(n) * n])?;
        let to = to.min(d.size);
        Some(Strips { d, from, to, y: from, r })
    }
    pub fn seed() -> u32 {
        SEED
    }
    pub fn random(&self) -> u32 {
        self.r
    }
    pub fn size(&self) -> usize {
        self.d.size
    }
    pub fn channels(&self) -> usize {
        self.d.channels
    }
    /// The next rows of all images, one image after the other: the same bytes as in `Decoded::rgba`
    pub fn next(&mut self, rows: usize, out: &mut Vec<u8>) {
        let (n, d, k) = (self.d.size, &self.d, self.d.head.kept);
        let rows = rows.min(self.to - self.y);
        out.clear();
        out.resize(rows * n * d.channels, 0);
        let (mut v, mut r) = ([0f32; 64], self.r);
        for i in 0..rows * n {
            let (at, kept) = (self.y * n + i, (self.y - self.from) * n + i);
            let id = d.id[at] as usize;
            if id == 0 {
                continue;
            }
            for (j, p) in d.planes.iter().enumerate() {
                v[j] = (p[kept] as f32 * UNIT + d.means[j][id] as f32 * MEAN) * d.head.step;
            }
            for (c, row) in d.head.matrix.chunks_exact(k.max(1)).enumerate() {
                let x: f32 = row.iter().zip(&v).map(|(a, b)| a * b).sum();
                r ^= r << 13;
                r ^= r >> 17;
                r ^= r << 5;
                let t = ((r & 0xffff) as f32 + (r >> 16) as f32) / 65536.0 - 1.0;
                out[(c / 4 * rows * n + i) * 4 + c % 4] = (x * 255.0 + 0.5 + 0.5 * t).clamp(0.0, 255.0) as u8;
            }
        }
        self.r = r;
        self.y += rows;
    }
}
