//! Fewer triangles for mirror images: bevels, round pipes with 32 sides, slats and screws cost a ray as much time as a wall and nobody sees them in a reflection.
//! Corners collapse onto a neighbour as long as they stay within `error` of every plane that has ever met in them (the planes themselves, not a mean of them: a thin
//! post on a large slab would drown in one). Nothing new is invented: a corner keeps the attributes of a vertex of the file, only its place may be the one of the
//! neighbour. Charts (what hangs together by shared vertices: one material, one island of the light map) never mix, and their borders count as planes too.
use glam::Vec4;
use rt_core::math::*;

/// Fewer vertices: vertex of the file whose attributes each of them has, place, corners of the triangles
#[derive(Default)]
pub struct Slim {
    pub src: Vec<u32>,
    pub p: Vec<f32>,
    pub tri: Vec<u32>,
}

/// a corner may slide this far without a vertex of its own chart at the goal (m): less than a texel of the light maps
const SLIP: f32 = 0.02;
/// more planes than that in one corner: it stays
const PLANES: usize = 28;

fn root(up: &mut [u32], mut i: u32) -> u32 {
    while up[i as usize] != i {
        up[i as usize] = up[up[i as usize] as usize];
        i = up[i as usize];
    }
    i
}
fn join(up: &mut [u32], a: u32, b: u32) {
    let (a, b) = (root(up, a), root(up, b));
    if a != b {
        up[a.max(b) as usize] = a.min(b);
    }
}

#[derive(Clone, Copy)]
struct Tri {
    /// place and vertex of every corner
    at: [u32; 3],
    v: [u32; 3],
}
const GONE: u32 = u32::MAX;

/// triangles around every place
struct Fans {
    from: Vec<u32>,
    list: Vec<u32>,
}
impl Fans {
    fn new(tris: &[Tri], places: usize) -> Fans {
        let mut from = vec![0u32; places + 1];
        for t in tris {
            for a in t.at {
                from[a as usize + 1] += 1;
            }
        }
        for i in 0..places {
            from[i + 1] += from[i];
        }
        let (mut next, mut list) = (from.clone(), vec![0u32; tris.len() * 3]);
        for (i, t) in tris.iter().enumerate() {
            for a in t.at {
                list[next[a as usize] as usize] = i as u32;
                next[a as usize] += 1;
            }
        }
        Fans { from, list }
    }
    fn of(&self, a: u32) -> &[u32] {
        &self.list[self.from[a as usize] as usize..self.from[a as usize + 1] as usize]
    }
}

/// `p`: x y z per vertex, `tri`: three vertices each, `uv`: place in the light map or empty, `error` and `tiny` in metres: loose pieces whose box is smaller than `tiny` are left out
pub fn slim(p: &[f32], tri: &[u32], uv: &[f32], error: f32, tiny: f32) -> Slim {
    let n = p.len() / 3;
    let at = |v: u32| vec3(p[v as usize * 3], p[v as usize * 3 + 1], p[v as usize * 3 + 2]);
    // ---------- vertices at the same spot (0.1 mm) are one place
    let key = |v: u32| (at(v) * 1e4).round().to_array().map(|x| x as i32);
    let mut order: Vec<([i32; 3], u32)> = (0..n as u32).map(|v| (key(v), v)).collect();
    order.sort_unstable();
    let (mut place, mut spot) = (vec![0u32; n], Vec::with_capacity(n / 2));
    for (i, &(k, v)) in order.iter().enumerate() {
        if i == 0 || order[i - 1].0 != k {
            spot.push(at(v));
        }
        place[v as usize] = spot.len() as u32 - 1;
    }
    drop(order);
    let mut tris: Vec<Tri> = tri
        .chunks_exact(3)
        .map(|c| Tri { at: [0, 1, 2].map(|k| place[c[k] as usize]), v: [c[0], c[1], c[2]] })
        .filter(|t| t.at[0] != t.at[1] && t.at[1] != t.at[2] && t.at[0] != t.at[2])
        .collect();
    // ---------- crumbs
    if tiny > 0.0 {
        let mut up: Vec<u32> = (0..spot.len() as u32).collect();
        for t in &tris {
            join(&mut up, t.at[0], t.at[1]);
            join(&mut up, t.at[1], t.at[2]);
        }
        let mut size = vec![(Vec3::splat(f32::MAX), Vec3::splat(f32::MIN)); spot.len()];
        for i in 0..spot.len() as u32 {
            let r = root(&mut up, i) as usize;
            size[r] = (size[r].0.min(spot[i as usize]), size[r].1.max(spot[i as usize]));
        }
        tris.retain(|t| {
            let (lo, hi) = size[root(&mut up, t.at[0]) as usize];
            (hi - lo).length() >= tiny
        });
    }
    // ---------- charts
    let mut chart: Vec<u32> = (0..n as u32).collect();
    for t in &tris {
        join(&mut chart, t.v[0], t.v[1]);
        join(&mut chart, t.v[1], t.v[2]);
    }
    for v in 0..n as u32 {
        chart[v as usize] = root(&mut chart, v);
    }
    // ---------- planes of every place: its triangles and, across them, the borders of its charts
    let mut planes: Vec<Vec<Vec4>> = vec![vec![]; spot.len()];
    let add = |list: &mut Vec<Vec4>, q: Vec4| {
        if !list.iter().any(|o| {
            let c = o.x * q.x + o.y * q.y + o.z * q.z;
            (c > 0.99995 && (o.w - q.w).abs() < 5e-4) || (c < -0.99995 && (o.w + q.w).abs() < 5e-4)
        }) {
            list.push(q);
        }
    };
    let mut edges: Vec<(u64, u32)> = Vec::with_capacity(tris.len() * 3); // both places of an edge, chart
    for t in &tris {
        for k in 0..3 {
            let (a, b) = (t.at[k], t.at[(k + 1) % 3]);
            edges.push(((a.min(b) as u64) << 32 | a.max(b) as u64, chart[t.v[k] as usize]));
        }
    }
    edges.sort_unstable();
    // an edge is inside of a chart if exactly two triangles of the chart meet there
    let inside = |a: u32, b: u32, c: u32| {
        let k = ((a.min(b) as u64) << 32 | a.max(b) as u64, c);
        let i = edges.partition_point(|e| *e < k);
        i + 1 < edges.len() && edges[i] == k && edges[i + 1] == k && edges.get(i + 2) != Some(&k)
    };
    for t in &tris {
        let q = t.at.map(|a| spot[a as usize]);
        let m = (q[1] - q[0]).cross(q[2] - q[0]);
        let l = m.length();
        if l < 1e-12 {
            continue;
        }
        let m = m / l;
        for a in t.at {
            add(&mut planes[a as usize], m.extend(-m.dot(q[0])));
        }
        for k in 0..3 {
            let (a, b) = (t.at[k], t.at[(k + 1) % 3]);
            if !inside(a, b, chart[t.v[k] as usize]) {
                let s = (q[(k + 1) % 3] - q[k]).cross(m).normalize_or_zero();
                let e = s.extend(-s.dot(q[k]));
                add(&mut planes[a as usize], e);
                add(&mut planes[b as usize], e);
            }
        }
    }
    drop(edges);
    // ---------- collapses, the cheapest first, in rounds: in one round nothing touches the same corner twice
    let far = |q: &[Vec4], v: Vec3| q.iter().fold(0.0f32, |m, o| m.max((o.x * v.x + o.y * v.y + o.z * v.z + o.w).abs()));
    let normal = |q: [Vec3; 3]| (q[1] - q[0]).cross(q[2] - q[0]);
    let mut had = vec![0u32; spot.len()];
    let mut wish: Vec<(f32, u32, u32)> = vec![];
    for turn in 1..=40u32 {
        let fans = Fans::new(&tris, spot.len());
        wish.clear();
        for t in &tris {
            for k in 0..3 {
                for (u, v) in [(t.at[k], t.at[(k + 1) % 3]), (t.at[(k + 1) % 3], t.at[k])] {
                    let (a, b) = (spot[u as usize], spot[v as usize]);
                    let list = &planes[u as usize];
                    if list.len() > PLANES {
                        continue;
                    }
                    let c = far(list, b);
                    if c <= error {
                        wish.push((c + 1e-4 * (b - a).length(), u, v)); // the shorter one first where nothing else speaks for either
                    }
                }
            }
        }
        wish.sort_unstable_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)).then(a.2.cmp(&b.2)));
        wish.dedup();
        let mut done = 0usize;
        for &(_, u, v) in &wish {
            if had[u as usize] == turn || had[v as usize] == turn {
                continue;
            }
            let (goal, start) = (spot[v as usize], spot[u as usize]);
            // vertex for a corner that moves: one of its own chart at the goal, the nearest in the light map
            let next = |w: u32| {
                let mut best = (f32::MAX, GONE);
                for &i in fans.of(v) {
                    let t = &tris[i as usize];
                    for k in 0..3 {
                        if t.at[k] == v && t.at[0] != GONE && chart[t.v[k] as usize] == chart[w as usize] {
                            let d = if uv.is_empty() { 0.0 } else { (0..2).map(|c| (uv[t.v[k] as usize * 2 + c] - uv[w as usize * 2 + c]).powi(2)).sum() };
                            if d < best.0 {
                                best = (d, t.v[k]);
                            }
                        }
                    }
                }
                best.1
            };
            let near = (goal - start).length() <= SLIP;
            let fits = fans.of(u).iter().all(|&i| {
                let t = &tris[i as usize];
                if t.at[0] == GONE || t.at.contains(&v) {
                    return true;
                }
                let k = (0..3).find(|&k| t.at[k] == u).unwrap();
                let was = t.at.map(|a| spot[a as usize]);
                let mut now = was;
                now[k] = goal;
                let (a, b) = (normal(was), normal(now));
                a.dot(b) > 0.35 * a.length() * b.length() && b.length() > 1e-9 && (near || next(t.v[k]) != GONE)
            });
            if !fits {
                continue;
            }
            let mut more = std::mem::take(&mut planes[u as usize]);
            for q in more.drain(..) {
                add(&mut planes[v as usize], q);
            }
            let moves: Vec<(u32, u32)> = fans.of(u).iter().filter_map(|&i| {
                let t = &tris[i as usize];
                if t.at[0] == GONE || t.at.contains(&v) {
                    return None;
                }
                let w = t.v[(0..3).find(|&k| t.at[k] == u).unwrap()];
                Some((i, match next(w) { GONE => w, x => x }))
            }).collect();
            for &i in fans.of(u) {
                if tris[i as usize].at.contains(&v) {
                    tris[i as usize].at = [GONE; 3];
                    done += 1;
                }
            }
            for (i, w) in moves {
                let t = &mut tris[i as usize];
                let k = (0..3).find(|&k| t.at[k] == u).unwrap();
                t.at[k] = v;
                t.v[k] = w;
            }
            had[u as usize] = turn;
            had[v as usize] = turn;
        }
        tris.retain(|t| t.at[0] != GONE);
        if done * 400 < tris.len().max(400) {
            break;
        }
    }
    // ---------- vertices of what is left
    let mut out = Slim { tri: Vec::with_capacity(tris.len() * 3), ..Default::default() };
    let mut corners: Vec<(u64, u32)> = Vec::with_capacity(tris.len() * 3);
    for (i, t) in tris.iter().enumerate() {
        for k in 0..3 {
            corners.push(((t.v[k] as u64) << 32 | t.at[k] as u64, (i * 3 + k) as u32));
        }
    }
    corners.sort_unstable();
    out.tri.resize(corners.len(), 0);
    for (i, &(k, c)) in corners.iter().enumerate() {
        if i == 0 || corners[i - 1].0 != k {
            out.src.push((k >> 32) as u32);
            out.p.extend(spot[k as u32 as usize].to_array());
        }
        out.tri[c as usize] = out.src.len() as u32 - 1;
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn area(p: &[f32], tri: &[u32]) -> f32 {
        let at = |v: u32| vec3(p[v as usize * 3], p[v as usize * 3 + 1], p[v as usize * 3 + 2]);
        tri.chunks_exact(3).map(|c| (at(c[1]) - at(c[0])).cross(at(c[2]) - at(c[0])).length() * 0.5).sum()
    }
    /// a flat grid keeps its outline and becomes two triangles; with two charts the line between them stays
    #[test]
    fn plane() {
        let n = 12u32;
        for split in [false, true] {
            let (mut p, mut t) = (vec![], vec![]);
            let mut quad = |x: f32, z: f32, chart: u32| {
                let _ = chart;
                let b = p.len() as u32 / 3;
                for (dx, dz) in [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)] {
                    p.extend([x + dx, 0.0, z + dz]);
                }
                t.extend([b, b + 2, b + 1, b, b + 3, b + 2]);
            };
            for z in 0..n {
                for x in 0..n {
                    quad(x as f32, z as f32, (split && x >= 5) as u32);
                }
            }
            // shared vertices inside of a chart
            let (mut q, mut map) = (vec![], std::collections::HashMap::new());
            let tri: Vec<u32> = t.iter().enumerate().map(|(i, &v)| {
                let k = [0, 1, 2].map(|c| (p[v as usize * 3 + c] * 10.0) as i32);
                let side = split && (i / 6) as u32 % n >= 5;
                *map.entry((k, side)).or_insert_with(|| {
                    q.extend(k.map(|x| x as f32 / 10.0));
                    q.len() as u32 / 3 - 1
                })
            }).collect();
            let s = slim(&q, &tri, &[], 0.01, 0.0);
            assert_eq!(s.tri.len() / 3, if split { 4 } else { 2 });
            assert!((area(&s.p, &s.tri) - (n * n) as f32).abs() < 1e-2);
        }
    }
    /// a pipe with 48 sides has fewer afterwards, is as long as before and nowhere thinner than the error allows
    #[test]
    fn pipe() {
        let (n, r, l) = (48u32, 0.15f32, 3.0f32);
        let (mut p, mut t) = (vec![], vec![]);
        for i in 0..n {
            let a = i as f32 / n as f32 * std::f32::consts::TAU;
            p.extend([r * a.cos(), r * a.sin(), 0.0, r * a.cos(), r * a.sin(), l]);
            let (a, b) = (2 * i, 2 * ((i + 1) % n));
            t.extend([a, b, a + 1, b, b + 1, a + 1]);
        }
        let s = slim(&p, &t, &[], 0.01, 0.0);
        assert!(s.tri.len() / 3 <= 40, "{}", s.tri.len() / 3);
        let whole = std::f32::consts::TAU * r * l;
        assert!((area(&s.p, &s.tri) - whole).abs() < 0.1 * whole);
        for c in s.tri.chunks_exact(3) {
            let m = c.iter().fold(Vec3::ZERO, |m, &v| m + vec3(s.p[v as usize * 3], s.p[v as usize * 3 + 1], 0.0)) / 3.0;
            assert!(m.length() > r - 0.03);
        }
    }
    /// loose crumbs go, a post on a slab stays
    #[test]
    fn crumbs() {
        let cube = |p: &mut Vec<f32>, t: &mut Vec<u32>, o: Vec3, s: Vec3| {
            let b = p.len() as u32 / 3;
            for i in 0..8 {
                p.extend((o + s * vec3((i & 1) as f32, (i >> 1 & 1) as f32, (i >> 2) as f32)).to_array());
            }
            for f in [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]] {
                t.extend([f[0], f[1], f[2], f[0], f[2], f[3]].map(|i| i + b));
            }
        };
        let (mut p, mut t) = (vec![], vec![]);
        cube(&mut p, &mut t, Vec3::ZERO, vec3(30.0, 0.3, 20.0));
        cube(&mut p, &mut t, vec3(5.0, 0.3, 5.0), vec3(0.05, 2.0, 0.05));
        cube(&mut p, &mut t, vec3(8.0, 0.5, 5.0), Vec3::splat(0.05));
        let s = slim(&p, &t, &[], 0.01, 0.12);
        assert_eq!(s.tri.len() / 3, 24);
    }
}
