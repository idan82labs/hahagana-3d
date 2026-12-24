//! CPU textures: RGBA8 mip chains with trilinear, repeating lookups. rt-core never touches files: a `TextureLoader` hands over decoded pixels.
use crate::math::{srgb_to_linear, vec3, Vec2, Vec3};
use std::sync::OnceLock;

/// Decoded RGBA8 image, row 0 = top (as in PNG and glTF: v = 0 is the first row)
#[derive(Clone, Default)]
pub struct Image {
    pub w: usize,
    pub h: usize,
    pub px: Vec<[u8; 4]>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Map {
    /// sRGB colour, a = opacity (foliage atlases)
    Albedo,
    /// tangent space normal, OpenGL convention (+Y up)
    Normal,
    /// R ambient occlusion, G roughness, B height (foliage: translucency mask)
    Arh,
}
impl Map {
    pub fn file_stem(self) -> &'static str {
        match self {
            Map::Albedo => "albedo",
            Map::Normal => "normal",
            Map::Arh => "arh",
        }
    }
}

/// Source of texture sets (CONTRACT 3.5: `assets/tex/<set>/…`, foliage atlases `assets/plants/<atlas>_…`). `None` = not available, the material's average colour is used.
pub trait TextureLoader {
    /// full mip chain (level 0 first) or just level 0
    fn load(&self, set: &str, map: Map) -> Option<Vec<Image>>;
}
/// No textures at all
pub struct NoTextures;
impl TextureLoader for NoTextures {
    fn load(&self, _: &str, _: Map) -> Option<Vec<Image>> {
        None
    }
}

#[derive(Clone)]
pub struct Texture {
    levels: Vec<Image>,
    srgb: bool,
}
pub(crate) fn srgb_lut() -> &'static [f32; 256] {
    static L: OnceLock<[f32; 256]> = OnceLock::new();
    L.get_or_init(|| std::array::from_fn(|i| srgb_to_linear(i as f32 / 255.0)))
}

impl Texture {
    pub fn new(mut levels: Vec<Image>, map: Map) -> Option<Texture> {
        let srgb = map == Map::Albedo;
        if levels.is_empty() || levels.iter().any(|l| l.w == 0 || l.h == 0 || l.px.len() != l.w * l.h) {
            return None;
        }
        while levels.last().unwrap().w.max(levels.last().unwrap().h) > 1 {
            levels.push(half(levels.last().unwrap(), srgb));
        }
        Some(Texture { levels, srgb })
    }
    pub fn size(&self) -> (usize, usize) {
        (self.levels[0].w, self.levels[0].h)
    }
    pub fn bytes(&self) -> usize {
        self.levels.iter().map(|l| l.px.len() * 4).sum()
    }
    #[inline]
    fn bilinear(&self, l: usize, uv: Vec2) -> [f32; 4] {
        let im = &self.levels[l];
        let (x, y) = ((uv.x - uv.x.floor()) * im.w as f32 - 0.5, (uv.y - uv.y.floor()) * im.h as f32 - 0.5);
        let (fx, fy) = (x - x.floor(), y - y.floor());
        let wrap = |i: i32, n: usize| if i < 0 { n - 1 } else if i as usize >= n { 0 } else { i as usize };
        let (x0, y0) = (x.floor() as i32, y.floor() as i32);
        let (xa, xb, ya, yb) = (wrap(x0, im.w), wrap(x0 + 1, im.w), wrap(y0, im.h), wrap(y0 + 1, im.h));
        let mut o = [0f32; 4];
        let lut = srgb_lut();
        for (px, w) in [
            (im.px[ya * im.w + xa], (1.0 - fx) * (1.0 - fy)),
            (im.px[ya * im.w + xb], fx * (1.0 - fy)),
            (im.px[yb * im.w + xa], (1.0 - fx) * fy),
            (im.px[yb * im.w + xb], fx * fy),
        ] {
            for c in 0..3 {
                o[c] += w * if self.srgb { lut[px[c] as usize] } else { px[c] as f32 * (1.0 / 255.0) };
            }
            o[3] += w * px[3] as f32 * (1.0 / 255.0);
        }
        o
    }
    /// `footprint` = width of the lookup in uv units (one repeat = 1)
    #[inline]
    pub fn sample(&self, uv: Vec2, footprint: f32) -> [f32; 4] {
        if !(uv.x.is_finite() && uv.y.is_finite()) {
            return [0.0, 0.0, 0.0, 1.0];
        }
        let lod = (footprint * self.levels[0].w as f32).max(1.0).log2().min((self.levels.len() - 1) as f32);
        let l = lod as usize;
        let f = lod - l as f32;
        let a = self.bilinear(l, uv);
        if f < 0.02 || l + 1 >= self.levels.len() {
            return a;
        }
        let b = self.bilinear(l + 1, uv);
        std::array::from_fn(|i| a[i] + (b[i] - a[i]) * f)
    }
    /// opacity only, finest level that is reasonable for a binary test
    #[inline]
    pub fn alpha(&self, uv: Vec2) -> f32 {
        if uv.x.is_finite() && uv.y.is_finite() { self.bilinear(0, uv)[3] } else { 1.0 }
    }
    /// linear mean colour (coarsest mip)
    pub fn mean(&self) -> Vec3 {
        let o = self.bilinear(self.levels.len() - 1, Vec2::ZERO);
        vec3(o[0], o[1], o[2])
    }
}

/// next mip level: box filter in linear light, colours weighted by opacity
fn half(a: &Image, srgb: bool) -> Image {
    let (w, h) = ((a.w / 2).max(1), (a.h / 2).max(1));
    let lut = srgb_lut();
    let mut px = Vec::with_capacity(w * h);
    for y in 0..h {
        for x in 0..w {
            let (mut c, mut al, mut n) = ([0f32; 3], 0f32, 0f32);
            for (dx, dy) in [(0, 0), (1, 0), (0, 1), (1, 1)] {
                let p = a.px[(y * 2 + dy).min(a.h - 1) * a.w + (x * 2 + dx).min(a.w - 1)];
                let o = p[3] as f32 + 0.01;
                for i in 0..3 {
                    c[i] += o * if srgb { lut[p[i] as usize] } else { p[i] as f32 / 255.0 };
                }
                al += p[3] as f32;
                n += o;
            }
            let enc = |v: f32| ((if srgb { crate::math::linear_to_srgb(v) } else { v }) * 255.0 + 0.5) as u8;
            px.push([enc(c[0] / n), enc(c[1] / n), enc(c[2] / n), (al * 0.25 + 0.5) as u8]);
        }
    }
    Image { w, h, px }
}

#[derive(Clone, Default)]
pub struct TextureSet {
    pub name: String,
    pub albedo: Option<Texture>,
    pub normal: Option<Texture>,
    pub arh: Option<Texture>,
}
impl TextureSet {
    pub fn load(name: &str, l: &dyn TextureLoader) -> TextureSet {
        let get = |m| l.load(name, m).and_then(|v| Texture::new(v, m));
        TextureSet { name: name.into(), albedo: get(Map::Albedo), normal: get(Map::Normal), arh: get(Map::Arh) }
    }
    pub fn is_empty(&self) -> bool {
        self.albedo.is_none() && self.normal.is_none() && self.arh.is_none()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::math::vec2;
    #[test]
    fn mips_keep_the_mean_and_lookups_repeat() {
        let mut im = Image { w: 64, h: 64, px: vec![] };
        for y in 0..64 {
            for x in 0..64 {
                im.px.push(if (x / 8 + y / 8) % 2 == 0 { [255, 128, 0, 255] } else { [0, 0, 0, 255] });
            }
        }
        let t = Texture::new(vec![im], Map::Albedo).unwrap();
        assert!((t.mean() - vec3(0.5, srgb_to_linear(128.0 / 255.0) / 2.0, 0.0)).length() < 0.01, "{}", t.mean());
        for uv in [vec2(0.06, 0.06), vec2(-3.94, 7.06), vec2(1.06, -0.94)] {
            assert!((t.sample(uv, 0.0)[0] - 1.0).abs() < 1e-3);
        }
        assert!((t.sample(vec2(0.3, 0.2), 1.0)[0] - 0.5).abs() < 0.02);
    }
}
