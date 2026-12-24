//! Coarse model of a merged mesh for the distance: the same steps as coarse() of src/world/lib/coarse.js, where they are explained, and the same result (test: src/core/test/coarse.mjs).
use crate::{
    js::{hypot, round},
    read,
};

/// The vertices that are left (numbers in the source), their new places and the triangles
#[derive(Default)]
pub struct Coarse {
    pub from: Vec<u32>,
    pub position: Vec<[f32; 3]>,
    pub index: Vec<u32>,
}

/// root of a tree of numbers, the way there gets shorter
fn root(up: &mut [u32], mut i: u32) -> u32 {
    while up[i as usize] != i {
        let next = up[up[i as usize] as usize];
        up[i as usize] = next;
        i = next;
    }
    i
}
fn d3(a: [f32; 3]) -> [f64; 3] {
    a.map(f64::from)
}
fn sub(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
fn sq(v: [f64; 3]) -> f64 {
    v[0] * v[0] + v[1] * v[1] + v[2] * v[2]
}
const NONE: u32 = u32::MAX;

/// index: triangles; bright(vertex): it shines, its surface has to stay the same; t: edges shorter than that go, limit * t = largest thing that shrinks to a point
pub fn coarse(p: &[[f32; 3]], index: &[u32], bright: impl Fn(usize) -> bool, t: f64, limit: f64) -> Coarse {
    let (nv, n) = (p.len(), index.len() / 3 * 3);
    // 1. corners
    let mask = ((nv as f64 * 1.6) as usize + 1).next_power_of_two().max(4) - 1;
    let q: Vec<[i32; 3]> = p.iter().map(|v| v.map(|x| round(x as f64 * 5000.0) as i32)).collect();
    let (mut table, mut corner, mut first, mut tri) = (vec![NONE; mask + 1], vec![NONE; nv], Vec::<u32>::new(), vec![0u32; n]);
    for (i, &v) in index[..n].iter().enumerate() {
        let c = &mut corner[v as usize];
        if *c == NONE {
            let [x, y, z] = q[v as usize];
            let h = (x.wrapping_mul(73856093) ^ y.wrapping_mul(19349663) ^ z.wrapping_mul(83492791)) as u32;
            let mut h = (h ^ h >> 15) as usize & mask;
            *c = loop {
                let e = &mut table[h];
                if *e == NONE {
                    *e = first.len() as u32;
                    first.push(v);
                    break *e;
                }
                if q[first[*e as usize] as usize] == q[v as usize] {
                    break *e;
                }
                h = (h + 1) & mask;
            };
        }
        tri[i] = *c;
    }
    drop((table, q));
    let nc = first.len();
    let place = |c: u32| p[first[c as usize] as usize];
    let after = |i: usize| if i % 3 == 2 { i - 2 } else { i + 1 };
    // 2. short edges, shortest first
    const B: usize = 24;
    let (t2, mut count) = (t * t, [0u32; B + 1]);
    let slot: Vec<u8> = (0..n)
        .map(|i| {
            let (a, b) = (tri[i], tri[after(i)]);
            let d = sq(sub(d3(place(a)), d3(place(b))));
            if a == b || d > t2 {
                return 255;
            }
            let s = ((d.sqrt() / t * B as f64) as usize).min(B - 1);
            count[s + 1] += 1;
            s as u8
        })
        .collect();
    (0..B).for_each(|i| count[i + 1] += count[i]);
    let mut edges = vec![0u32; count[B] as usize];
    for (i, &s) in slot.iter().enumerate().filter(|(_, &s)| s < 255) {
        edges[count[s as usize] as usize] = i as u32;
        count[s as usize] += 1;
    }
    drop(slot);
    let far = (t * limit) * (t * limit);
    let mut up: Vec<u32> = (0..nc as u32).collect();
    let mut bounds: Vec<[[f32; 3]; 2]> = (0..nc as u32).map(|i| [place(i); 2]).collect();
    for &e in &edges {
        let (x, y) = (root(&mut up, tri[e as usize]), root(&mut up, tri[after(e as usize)]));
        if x == y {
            continue;
        }
        let ([al, ah], [bl, bh]) = (bounds[x as usize], bounds[y as usize]);
        let (lo, hi): ([f32; 3], [f32; 3]) = (std::array::from_fn(|c| al[c].min(bl[c])), std::array::from_fn(|c| ah[c].max(bh[c])));
        if sq(sub(d3(hi), d3(lo))) <= far {
            up[y as usize] = x;
            bounds[x as usize] = [lo, hi];
        }
    }
    drop(edges);
    // 3. where the groups meet
    #[derive(Clone, Copy, Default)]
    struct Group {
        m: [f64; 14],
    }
    let (mut group, mut groups) = (vec![NONE; nc], Vec::<Group>::new());
    for i in 0..nc as u32 {
        let r = root(&mut up, i) as usize;
        if r as u32 != i && group[r] == NONE {
            group[r] = groups.len() as u32;
            groups.push(Group::default());
        }
    }
    for i in 0..nc as u32 {
        let g = group[root(&mut up, i) as usize];
        if g != NONE {
            let m = &mut groups[g as usize].m;
            let v = d3(place(i));
            (0..3).for_each(|c| m[10 + c] += v[c]);
            m[13] += 1.0;
        }
    }
    let corners = |i: usize| -> [[f64; 3]; 3] { std::array::from_fn(|k| d3(p[index[i + k] as usize])) };
    for i in (0..n).step_by(3) {
        let r: [u32; 3] = std::array::from_fn(|k| root(&mut up, tri[i + k]));
        let g = r.map(|r| group[r as usize]);
        if r[0] == r[1] || r[1] == r[2] || r[2] == r[0] || g == [NONE; 3] {
            continue;
        }
        let [u, v, w] = corners(i);
        let o = cross(sub(v, u), sub(w, u));
        let a = hypot(&o);
        if a < 1e-10 {
            continue;
        }
        let [x, y, z] = o.map(|x| x / a);
        let d = x * u[0] + y * u[1] + z * u[2];
        for g in g.into_iter().filter(|&g| g != NONE) {
            let m = &mut groups[g as usize].m;
            for (m, v) in m.iter_mut().zip([a * x * x, a * x * y, a * x * z, a * y * y, a * y * z, a * z * z, a * x * d, a * y * d, a * z * d, a]) {
                *m += v;
            }
        }
    }
    for Group { m } in &mut groups {
        let k = 1.0 / m[13];
        let mid @ [x, y, z] = [m[10] * k, m[11] * k, m[12] * k];
        let e = m[9] * 2e-3 + 1e-12;
        let (a, b, c, d, f, h) = (m[0] + e, m[1], m[2], m[3] + e, m[4], m[5] + e);
        let (px, py, pz) = (m[6] + e * x, m[7] + e * y, m[8] + e * z);
        let det = a * (d * h - f * f) - b * (b * h - f * c) + c * (b * f - d * c);
        let mut at = mid;
        if det > 0.0 {
            let s = [
                (px * (d * h - f * f) - b * (py * h - f * pz) + c * (py * f - d * pz)) / det,
                (a * (py * h - f * pz) - px * (b * h - f * c) + c * (b * pz - py * c)) / det,
                (a * (d * pz - py * f) - b * (b * pz - py * c) + px * (b * f - d * c)) / det,
            ];
            if sq(sub(s, mid)) < far {
                at = s;
            }
        }
        m[..3].copy_from_slice(&at);
    }
    // 4. pieces that would lose much of their surface keep all their corners
    let mut piece: Vec<u32> = (0..nc as u32).collect();
    for i in (0..n).step_by(3) {
        let (a, b) = (root(&mut piece, tri[i]), root(&mut piece, tri[i + 1]));
        if a != b {
            piece[b as usize] = a;
        }
        let (c, d) = (root(&mut piece, tri[i + 2]), root(&mut piece, a));
        if c != d {
            piece[c as usize] = d;
        }
    }
    let (mut area, mut ext) = (vec![[0f32; 2]; nc], vec![[[0f32; 3]; 2]; nc]);
    for i in 0..nc as u32 {
        let q = root(&mut piece, i);
        let (v, w, [lo, hi]) = (d3(place(i)), d3(place(q)), &mut ext[q as usize]);
        for c in 0..3 {
            let d = v[c] - w[c];
            if d < lo[c] as f64 {
                lo[c] = d as f32;
            }
            if d > hi[c] as f64 {
                hi[c] = d as f32;
            }
        }
    }
    let size = |[a, b, c]: [[f64; 3]; 3]| hypot(&cross(sub(b, a), sub(c, a)));
    for i in (0..n).step_by(3) {
        let q = root(&mut piece, tri[i]) as usize;
        area[q][0] = (area[q][0] as f64 + size(corners(i))) as f32;
        let r: [u32; 3] = std::array::from_fn(|k| root(&mut up, tri[i + k]));
        if r[0] == r[1] || r[1] == r[2] || r[2] == r[0] {
            continue;
        }
        let moved = r.map(|r| match group[r as usize] {
            NONE => d3(place(r)),
            g => std::array::from_fn(|c| groups[g as usize].m[c]),
        });
        area[q][1] = (area[q][1] as f64 + size(moved)) as f32;
    }
    for i in 0..nc as u32 {
        let q = root(&mut piece, i);
        let ([was, is], [lo, hi]) = (area[q as usize].map(f64::from), ext[q as usize]);
        if is < if bright(first[q as usize] as usize) { 0.97 } else { 0.75 } * was && sq(sub(d3(hi), d3(lo))) > far * 4.0 {
            up[i as usize] = i;
            group[i as usize] = NONE;
        }
    }
    // 5. what is left
    let mut out = Coarse::default();
    let mut next = vec![NONE; nv];
    for i in (0..n).step_by(3) {
        let r: [u32; 3] = std::array::from_fn(|k| root(&mut up, tri[i + k]));
        if r[0] == r[1] || r[1] == r[2] || r[2] == r[0] {
            continue;
        }
        for &v in &index[i..i + 3] {
            let e = &mut next[v as usize];
            if *e == NONE {
                *e = out.from.len() as u32;
                out.from.push(v);
            }
            out.index.push(*e);
        }
    }
    out.position = Vec::with_capacity(out.from.len());
    for &v in &out.from {
        let g = group[root(&mut up, corner[v as usize]) as usize];
        out.position.push(if g == NONE { p[v as usize] } else { std::array::from_fn(|c| groups[g as usize].m[c] as f32) });
    }
    out
}

/// `rows`: number of the material of every vertex as u16, `row_step` numbers apart, null = none shines; `bright`: list of the rows that do; `out` = [vertices, address of `from`, of the places, triangle corners, address of the index]
/// # Safety
/// Addresses and lengths are right
#[no_mangle]
pub unsafe extern "C" fn coarse_new(p: *const [f32; 3], nv: usize, index: *const u32, n: usize, rows: *const u16, row_step: usize, bright: *const u16, n_bright: usize, t: f64, limit: f64, out: *mut [usize; 5]) -> *mut Coarse {
    let bright = read(bright, n_bright);
    let shines = |v: usize| !rows.is_null() && bright.contains(&rows.add(v * row_step).read());
    let c = Box::new(coarse(read(p, nv), read(index, n), shines, t, limit));
    *out = [c.from.len(), c.from.as_ptr() as usize, c.position.as_ptr() as usize, c.index.len(), c.index.as_ptr() as usize];
    Box::into_raw(c)
}
/// the vertices that are left of another attribute, `bytes` each
/// # Safety
/// `src` has all vertices of the source, `to` room for those that are left
#[no_mangle]
pub unsafe extern "C" fn coarse_pick(c: *const Coarse, src: *const u8, bytes: usize, to: *mut u8) {
    for (i, &v) in (*c).from.iter().enumerate() {
        std::ptr::copy_nonoverlapping(src.add(v as usize * bytes), to.add(i * bytes), bytes);
    }
}
/// # Safety
/// `c` comes from `coarse_new` and is not used again
#[no_mangle]
pub unsafe extern "C" fn coarse_free(c: *mut Coarse) {
    drop(Box::from_raw(c));
}
