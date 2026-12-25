//! No real edge is sharp. Where two faces of a thing meet at a convex edge, every triangle knows the normal on the other side; close to the edge the shaders lean their normal
//! towards it as if the last millimetres were rounded off (src/render/glsl/uber_wear.glsl.js does the same with the normals on the screen).
use rt_core::math::*;
use rt_core::scene::{Mesh, CLOSED};

const NONE: u32 = u32::MAX;

fn mix(h: u64, x: u32) -> u64 {
    (h ^ x as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15).rotate_left(29)
}
/// Equal numbers for corners in the same place
fn weld(m: &Mesh) -> Vec<u32> {
    let size = (2 * m.verts.len()).next_power_of_two().max(16);
    let mut slots = vec![NONE; size];
    let mut place = |i: usize| {
        let p = m.verts[i].pos;
        // + 0.0 turns -0 into 0
        let mut k = (p.iter().fold(0, |h, x| mix(h, (x + 0.0).to_bits())) >> 24) as usize & (size - 1);
        loop {
            let j = slots[k];
            if j == NONE {
                slots[k] = i as u32;
                return i as u32;
            }
            if m.verts[j as usize].pos == p {
                return j;
            }
            k = (k + 1) & (size - 1);
        }
    };
    (0..m.verts.len()).map(&mut place).collect()
}

/// For every triangle the normal beyond the edges opposite to its first, second and third corner (octahedral), 0 = nothing to round. `skip(material)`: things without edges
pub fn neighbours(m: &Mesh, skip: &dyn Fn(usize) -> bool) -> Vec<[u32; 3]> {
    let id = weld(m);
    let size = (6 * m.tris.len()).next_power_of_two().max(16);
    // sides of triangles, found by their two corners in the order in which the triangle runs through them
    let mut slots = vec![NONE; size];
    let ends = |h: u32| {
        let (t, i) = (m.tris[h as usize / 3], h as usize % 3);
        [t[(i + 1) % 3], t[(i + 2) % 3]]
    };
    let place = |slots: &[u32], a: u32, b: u32| {
        let mut k = (mix(mix(0, a), b) >> 24) as usize & (size - 1);
        while slots[k] != NONE && ends(slots[k]).map(|v| id[v as usize]) != [a, b] {
            k = (k + 1) & (size - 1);
        }
        k
    };
    let on = |t: usize| !skip((m.mat[t] & !CLOSED) as usize);
    for h in (0..3 * m.tris.len()).filter(|h| on(h / 3)) {
        let [a, b] = ends(h as u32).map(|v| id[v as usize]);
        let k = place(&slots, a, b);
        if slots[k] == NONE {
            slots[k] = h as u32;
        }
    }
    let face = |t: usize| { let [a, b, c] = m.tri(t as u32); (b - a).cross(c - a).normalize_or_zero() };
    // smooth normal in the middle of a side, on the side of the winding
    let middle = |h: u32, n: Vec3| {
        ends(h).map(|v| { let s = oct_decode(m.verts[v as usize].normal); if s.dot(n) < 0.0 { -s } else { s } }).iter().sum::<Vec3>().normalize_or_zero()
    };
    (0..m.tris.len()).map(|t| {
        let mut out = [0; 3];
        let n = face(t);
        if n == Vec3::ZERO || !on(t) {
            return out;
        }
        for (i, o) in out.iter_mut().enumerate() {
            let h = (3 * t + i) as u32;
            let [a, b] = ends(h);
            // the neighbour runs through the same two corners the other way round
            let other = slots[place(&slots, id[b as usize], id[a as usize])];
            if other == NONE {
                continue;
            }
            let q = face(other as usize / 3);
            let along = Vec3::from(m.verts[b as usize].pos) - Vec3::from(m.verts[a as usize].pos);
            // flat, hollow, or the back of a sheet without thickness
            if n.cross(q).dot(along) <= 0.0 || n.dot(q) < -0.5 {
                continue;
            }
            let s = middle(other, q);
            if s.distance_squared(middle(h, n)) > 0.02 {
                *o = oct_encode(s).max(1);
            }
        }
        out
    }).collect()
}

#[test]
fn a_box_has_twelve_edges() {
    use rt_core::scene::Vertex;
    let mut m = Mesh::default();
    for k in 0..6u32 {
        let n = Vec3::AXES[k as usize / 2] * if k % 2 == 0 { 1.0 } else { -1.0 };
        let u = Vec3::AXES[(k as usize / 2 + 1) % 3];
        let v = n.cross(u);
        for (a, b) in [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)] {
            m.verts.push(Vertex::new(n + u * a + v * b, n, Vec2::ZERO));
        }
        m.tris.extend([[4 * k, 4 * k + 1, 4 * k + 2], [4 * k, 4 * k + 2, 4 * k + 3]]);
        m.mat.extend([0, 0]);
    }
    for (t, e) in neighbours(&m, &|_| false).iter().enumerate() {
        // two sides of the box and the diagonal
        assert_eq!(e.iter().filter(|&&x| x != 0).count(), 2);
        let (p, own) = (m.tri(t as u32), Vec3::AXES[t / 4] * if t / 2 % 2 == 0 { 1.0 } else { -1.0 });
        for (i, x) in e.iter().enumerate().filter(|x| *x.1 != 0) {
            let (n, middle) = (oct_decode(*x), (p[(i + 1) % 3] + p[(i + 2) % 3]) * 0.5);
            assert!(n.dot(own).abs() < 1e-3 && n.dot(middle) > 0.999, "{t} {i}: {n}");
        }
    }
    assert!(neighbours(&m, &|_| true).iter().all(|e| *e == [0; 3]));
    // inside out, as a room: nothing convex
    m.tris.iter_mut().for_each(|t| t.swap(1, 2));
    assert!(neighbours(&m, &|_| false).iter().all(|e| *e == [0; 3]));
}
