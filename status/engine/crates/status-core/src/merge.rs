//! Many primitives become one compact geometry: mergeParts() of src/render/mat_geometry.js, same bytes (test: src/core/test/merge.mjs).
use crate::js::hypot;

/// Values of an attribute as three.js holds them: address (0 = none), type (`get`), numbers per vertex, stride and first one in numbers, 1 = whole numbers stand for 0 .. 1 or -1 .. 1
#[repr(C)]
#[derive(Clone, Copy)]
pub struct Attr {
    at: f64,
    kind: f64,
    size: f64,
    stride: f64,
    first: f64,
    normalized: f64,
}
#[repr(C)]
pub struct Part {
    n: f64,
    n_index: f64,
    /// address, bytes per number; 0 = the vertices in their order
    index: [f64; 2],
    material: f64,
    office: f64,
    /// 0 = stands as it is, 1 = matrices, -1 = matrices that mirror it
    turn: f64,
    matrix: [f64; 16],
    normals: [f64; 9],
    /// position, normal, uv, colour, second uv, pane, wind, office
    attrs: [Attr; 8],
}
/// Addresses of the arrays to be filled, null = not wanted; index: 2 or 4 bytes per number; `bounds` (least and greatest x, y, z) grow
#[repr(C)]
pub struct Out {
    position: *mut [f32; 3],
    normal: *mut [i16; 4],
    uv: *mut [f32; 2],
    ids: *mut [u16; 2],
    color: *mut [u8; 4],
    uv1: *mut [u16; 2],
    pane: *mut [f32; 4],
    wind: *mut [u8; 4],
    index: *mut u8,
    wide: u32,
    bounds: [f32; 6],
}

impl Attr {
    fn there(&self) -> bool {
        self.at != 0.0
    }
    /// all values as f32, `N` per vertex; 0 where the attribute has fewer
    unsafe fn each<const N: usize>(&self, n: usize, mut f: impl FnMut(usize, [f32; N])) {
        let (s, stride, first) = ((self.size as usize).min(N), self.stride as usize, self.first as usize);
        let unit = self.normalized != 0.0;
        macro_rules! run {
            ($t:ty, $scale:expr) => {{
                let p = (self.at as usize as *const $t).add(first);
                for i in 0..n {
                    let mut v = [0f32; N];
                    for (c, v) in v.iter_mut().enumerate().take(s) {
                        let x = p.add(i * stride + c).read() as f64;
                        *v = if unit { (x / $scale).max(-1.0) } else { x } as f32;
                    }
                    f(i, v);
                }
            }};
        }
        match self.kind as u32 {
            0 => {
                let p = (self.at as usize as *const f32).add(first);
                for i in 0..n {
                    let mut v = [0f32; N];
                    (0..s).for_each(|c| v[c] = p.add(i * stride + c).read());
                    f(i, v);
                }
            }
            1 => run!(i8, 127.0),
            2 => run!(u8, 255.0),
            3 => run!(i16, 32767.0),
            4 => run!(u16, 65535.0),
            _ => run!(u32, 4294967295.0),
        }
    }
}
/// what JavaScript stores in arrays of whole numbers: cut off, modulo
fn cut(x: f64) -> i64 {
    x as i64
}
fn unit(n: [f64; 3]) -> [i16; 3] {
    let l = 32767.0 / Some(hypot(&n)).filter(|&l| l != 0.0).unwrap_or(1.0);
    n.map(|x| cut(x * l) as i16)
}

/// One primitive; `first` = number of its first vertex in the whole
/// # Safety
/// Addresses and lengths are right; `out` has room for all of it
pub unsafe fn merge(p: &Part, first: u32, out: &mut Out) {
    let (n, [position, normal, uv, color, uv1, pane, wind, office]) = (p.n as usize, p.attrs);
    let (e, q, turned) = (&p.matrix, &p.normals, p.turn != 0.0);
    let (mut lo, mut hi) = ([f32::INFINITY; 3], [f32::NEG_INFINITY; 3]);
    position.each::<3>(n, |i, v| {
        let [x, y, z] = v.map(f64::from);
        let v = if turned { std::array::from_fn(|c| (e[c] * x + e[c + 4] * y + e[c + 8] * z + e[c + 12]) as f32) } else { v };
        for c in 0..3 {
            (lo[c], hi[c]) = (lo[c].min(v[c]), hi[c].max(v[c]));
        }
        out.position.add(i).write(v);
    });
    for c in 0..3 {
        (out.bounds[c], out.bounds[c + 3]) = (out.bounds[c].min(lo[c]), out.bounds[c + 3].max(hi[c]));
    }
    normal.each::<3>(n, |i, v| {
        let [x, y, z] = v.map(f64::from);
        let [x, y, z] = unit(if turned { std::array::from_fn(|c| q[c] * x + q[c + 3] * y + q[c + 6] * z) } else { [x, y, z] });
        out.normal.add(i).write([x, y, z, 0]);
    });
    if uv.there() {
        uv.each::<2>(n, |i, v| out.uv.add(i).write(v));
    }
    let row = p.material as u16;
    if office.there() {
        office.each::<1>(n, |i, v| out.ids.add(i).write([row, cut(crate::js::round(v[0] as f64)) as u16]));
    } else {
        std::slice::from_raw_parts_mut(out.ids, n).fill([row, p.office as u16]);
    }
    if !out.color.is_null() && color.there() {
        let alpha = color.size > 3.0;
        color.each::<4>(n, |i, v| {
            let [r, g, b, a] = v.map(|x| cut(x as f64 * 255.0 + 0.5) as u8);
            out.color.add(i).write([r, g, b, if alpha { a } else { 255 }]);
        });
    }
    if !out.uv1.is_null() {
        if uv1.there() {
            uv1.each::<2>(n, |i, v| out.uv1.add(i).write(v.map(|x| cut((x as f64).max(0.0).min(1.0) * 65535.0 + 0.5) as u16)));
        } else {
            std::slice::from_raw_parts_mut(out.uv1, n).fill([65535; 2]);
        }
    }
    if !out.pane.is_null() && pane.there() {
        pane.each::<4>(n, |i, v| out.pane.add(i).write(v));
    }
    if !out.wind.is_null() && wind.there() {
        wind.each::<2>(n, |i, v| {
            let [a, b] = v.map(f64::from);
            out.wind.add(i).write([cut(a.max(0.0).min(1.0) * 255.0) as u8, cut((b - b.floor()) * 255.0) as u8, 0, 0]);
        });
    }
    let [at, bytes] = p.index.map(|v| v as usize);
    let ni = p.n_index as usize;
    match bytes {
        _ if at == 0 => out.numbers((0..ni as u32).map(|i| i + first)),
        2 => out.triangles(std::slice::from_raw_parts(at as *const u16, ni), first, p.turn < 0.0),
        _ => out.triangles(std::slice::from_raw_parts(at as *const u32, ni), first, p.turn < 0.0),
    }
}
impl Out {
    unsafe fn numbers(&mut self, all: impl Iterator<Item = u32>) {
        if self.wide != 0 {
            all.enumerate().for_each(|(i, v)| (self.index as *mut u32).add(i).write(v));
        } else {
            all.enumerate().for_each(|(i, v)| (self.index as *mut u16).add(i).write(v as u16));
        }
    }
    unsafe fn triangles<T: Copy + Into<u32>>(&mut self, index: &[T], first: u32, flip: bool) {
        if flip {
            self.numbers(index.chunks_exact(3).flat_map(|t| [t[0], t[2], t[1]]).map(|i| i.into() + first));
        } else {
            self.numbers(index.iter().map(|&i| i.into() + first));
        }
    }
}

/// # Safety
/// `part` and `out` as src/render/merge.js writes them
#[no_mangle]
pub unsafe extern "C" fn merge_part(part: *const Part, first: u32, out: *mut Out) {
    merge(&*part, first, &mut *out)
}
