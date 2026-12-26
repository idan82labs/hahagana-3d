//! The cell hierarchy against rt-core on soups: same hits, distances and triangles.
use rt_core::bvh::{Blas, BlasCfg, Hit, Opaque, Prep, T, V};
use rt_core::glb;
use rt_core::material::MaterialTable;
use rt_core::math::*;
use rt_core::testscene::{Rng, Soup};
use rt_wasm::build::{build, Mesh, Part, Settings};
use rt_wasm::cells::*;
use rt_wasm::trace::{Stats, World};

fn mesh(s: &Soup) -> Mesh {
    let mut m = Mesh::default();
    let p: Vec<f32> = s.p.iter().flat_map(|p| p.to_array()).collect();
    let i: Vec<u32> = s.i.iter().flatten().copied().collect();
    m.add(Part { p: &p, tri: &i, ..Default::default() }, &Affine3A::IDENTITY);
    m
}
type D = [f64; 3];
fn dbl(v: Vec3) -> D {
    v.to_array().map(|x| x as f64)
}
fn sub(a: D, b: D) -> D {
    std::array::from_fn(|i| a[i] - b[i])
}
fn cross(a: D, b: D) -> D {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
fn dot(a: D, b: D) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
/// Nearest hit by brute force in double precision, on the snapped corners: (t, triangle)
fn brute(m: &Mesh, g: &Grid, o: Vec3, d: Vec3) -> Option<(f64, u32)> {
    let (o, d) = (dbl(o), dbl(d));
    let mut best = None;
    for (i, t) in m.tri.iter().enumerate() {
        let p = t.map(|v| sub(dbl(g.point(g.corner(m.p[v as usize]))), o));
        let n = cross(sub(p[1], p[0]), sub(p[2], p[0]));
        if dot(n, d).abs() < 1e-14 {
            continue;
        }
        let e = [dot(d, cross(p[1], p[2])), dot(d, cross(p[2], p[0])), dot(d, cross(p[0], p[1]))];
        let t = dot(p[0], n) / dot(n, d);
        if (e.iter().all(|&x| x >= 0.0) || e.iter().all(|&x| x <= 0.0)) && t > 0.0 && best.map_or(true, |b: (f64, u32)| t < b.0) {
            best = Some((t, i as u32));
        }
    }
    best
}
fn soup(r: &mut Rng, n: u32, size: f32) -> Soup {
    let mut s = Soup::default();
    for i in 0..n {
        let c = r.v3() * vec3(40.0, 12.0, 40.0);
        if i % 3 == 0 {
            s.boxy(c, c + r.v3() * size + 0.01);
        } else {
            let f = Frame::new(uniform_sphere(r.v2()));
            let (a, b) = (f.t * r.range(0.02, size), f.b * r.range(0.02, size));
            s.quad(c - a - b, c + a - b, c + a + b, c - a + b);
        }
    }
    s
}

#[test]
fn same_hits_as_brute_force() {
    let mut r = Rng::new(11);
    let flags = [1u8; 512]; // everything two-sided
    let (mut rays, mut hits, mut odd) = (0, 0, 0);
    for round in 0..6 {
        let s = soup(&mut r, [40, 300, 600][round % 3], [6.0, 1.5, 0.6][round % 3]);
        let m = mesh(&s);
        for grid in [None, Some(Grid::cube(vec3(20.0, 5.0, 20.0), 327.68))] {
            let cfg = Settings { split: [0.0, 0.5][round % 2], wide: round % 3 == 0, ..Default::default() };
            let b = build(&m, &flags, grid, &cfg);
            let g = b.grid.unwrap();
            let w = World { cells: &b.sheet.cells, grid: g, roots: [b.root, 0], holes: false, both: false, wide: cfg.wide };
            for _ in 0..4000 {
                let o = (r.v3() * 1.4 - 0.2) * vec3(40.0, 12.0, 40.0);
                let d = uniform_sphere(r.v2());
                let mut st = Stats::default();
                let h = w.trace(o, d, 1000.0, false, &mut st);
                let any = w.trace(o, d, 1000.0, true, &mut st);
                assert_eq!(any.is_hit(), h.is_hit());
                let e = brute(&m, &g, o, d);
                rays += 1;
                match (h.is_hit(), e) {
                    (false, None) => {}
                    (true, Some((t, i))) => {
                        hits += 1;
                        let src = b.sheet.src[(h.prim >> 1) as usize][(h.prim & 1) as usize];
                        if (h.t as f64 - t).abs() > 2e-5 * (20.0 + t) || (src != i && (h.t as f64 - t).abs() > 1e-5) {
                            odd += 1;
                        } else {
                            let (_, n) = w.triangle(&h);
                            let t = m.tri[i as usize].map(|v| m.p[v as usize]);
                            let k = (t[1] - t[0]).cross(t[2] - t[0]).normalize_or_zero();
                            assert!(n.dot(k) > 0.99 || (t[1] - t[0]).cross(t[2] - t[0]).length() < 1e-3 || src != i, "{n} {k}");
                        }
                    }
                    _ => odd += 1,
                }
            }
        }
    }
    println!("{rays} rays, {hits} hits, {odd} differ");
    assert!(odd * 5000 < rays, "{odd} of {rays}");
}

/// All meshes of a file as one, empty if it is compressed
fn file(path: &std::path::Path, lod: &str) -> Mesh {
    let mut table = MaterialTable::default();
    let mut m = Mesh::default();
    for n in match glb::parse(&std::fs::read(path).unwrap(), &mut table, |n, t| glb::wanted(lod, n, t)) {
        Err(e) if e.starts_with("compressed") => vec![],
        n => n.unwrap(),
    } {
        let p: Vec<f32> = n.mesh.verts.iter().flat_map(|v| v.pos).collect();
        let i: Vec<u32> = n.mesh.tris.iter().flatten().copied().collect();
        m.add(Part { p: &p, tri: &i, ..Default::default() }, &Affine3A::IDENTITY);
    }
    m
}
/// Real files against rt-core's own hierarchy on the unsnapped corners. Those of the page are compressed by now: RT_GEO=folder with the originals
#[test]
fn same_hits_as_rt_core_on_files() {
    let here = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../assets/furniture");
    let mut files: Vec<_> = std::fs::read_dir(here).unwrap().map(|f| f.unwrap().path()).filter(|p| p.extension().is_some_and(|e| e == "glb")).collect();
    files.sort();
    files = files.into_iter().step_by(9).collect();
    if let Ok(dir) = std::env::var("RT_GEO") {
        files.extend(std::fs::read_dir(dir).unwrap().map(|f| f.unwrap().path()).filter(|p| p.extension().is_some_and(|e| e == "glb")));
    }
    let (mut r, flags) = (Rng::new(21), [1u8; 512]);
    let (mut all, mut hits, mut miss, mut far, mut twin) = (0, 0, 0, 0, 0);
    for f in &files {
        let m = file(f, "LOD0");
        if m.tri.is_empty() {
            continue;
        }
        let cfg = Settings { passes: 1, wide: f.to_string_lossy().len() % 2 == 0, ..Default::default() };
        let b = build(&m, &flags, None, &cfg);
        let g = b.grid.unwrap();
        let w = World { cells: &b.sheet.cells, grid: g, roots: [b.root, 0], holes: false, both: false, wide: cfg.wide };
        let e = Blas::build(m.tri.len(), |i| m.tri[i as usize].map(|v| m.p[v as usize]), |_| 0, BlasCfg::default());
        let (size, cell) = (b.bounds.extent(), 1.0 / (g.s * Grid::SUB));
        let (mut from, mut odd) = (None, [0; 3]);
        for i in 0..8000 {
            // half of them anywhere, half of them mirrored at the surface that the one before hit
            let (o, d) = from.take().unwrap_or_else(|| (b.bounds.lo + (r.v3() * 1.6 - 0.3) * size.max(Vec3::splat(0.2 * size.max_element())), uniform_sphere(r.v2())));
            let mut x = Hit::new(500.0);
            e.closest::<V, T>(&Prep::new(o, d, 0.0), e.tree.root, 0, &mut x, &mut Opaque);
            let h = w.trace(o, d, 500.0, false, &mut Stats::default());
            all += 1;
            if x.is_hit() != h.is_hit() {
                odd[0] += 1;
            } else if x.is_hit() {
                hits += 1;
                let t = m.tri[x.prim as usize].map(|v| m.p[v as usize]);
                let n = (t[1] - t[0]).cross(t[2] - t[0]).normalize_or(Vec3::Y);
                let slack = 4.0 * cell / n.dot(d).abs().max(1e-3) + 2e-6 * (x.t + size.max_element());
                if (x.t - h.t).abs() > slack {
                    odd[1] += 1;
                } else if b.sheet.src[(h.prim >> 1) as usize][(h.prim & 1) as usize] != x.prim {
                    odd[2] += 1; // same place, other triangle: shared edges and faces that lie on each other
                }
                if i % 2 == 0 {
                    let n = if n.dot(d) > 0.0 { -n } else { n };
                    from = Some((o + d * x.t + n * 0.01, d - n * (2.0 * d.dot(n))));
                }
            }
        }
        println!("{:40} {:7} tris: hit or miss {:3}, distance {:3}, twin {:4} of 8000", f.file_name().unwrap().to_string_lossy(), m.tri.len(), odd[0], odd[1], odd[2]);
        (miss, far, twin) = (miss + odd[0], far + odd[1], twin + odd[2]);
    }
    println!("{all} rays, {hits} hits: {miss} hit or miss, {far} other distance, {twin} same place on another triangle");
    assert!((miss + far) * 1000 < all, "{miss} + {far} of {all}");
}
