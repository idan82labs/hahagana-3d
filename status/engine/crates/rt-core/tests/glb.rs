//! GLB reader: hierarchy, LODs, tags, custom attributes, quantised and interleaved layouts, broken files; lightmap coordinates through the scene build
use rt_core::glb::{self, RtTag};
use rt_core::material::{Material, MaterialTable};
use rt_core::math::*;
use rt_core::scene::*;
use serde_json::{json, Value};

#[derive(Default)]
struct File {
    bin: Vec<u8>,
    views: Vec<Value>,
    acc: Vec<Value>,
}
impl File {
    fn raw(&mut self, kind: &str, comp: u32, count: usize, stride: Option<usize>, normalized: bool, bytes: &[u8]) -> usize {
        self.bin.resize(self.bin.len().next_multiple_of(4), 0);
        let mut v = json!({ "buffer": 0, "byteOffset": self.bin.len(), "byteLength": bytes.len() });
        if let Some(s) = stride {
            v["byteStride"] = s.into();
        }
        self.views.push(v);
        self.bin.extend_from_slice(bytes);
        self.acc.push(json!({ "bufferView": self.views.len() - 1, "componentType": comp, "count": count, "type": kind, "normalized": normalized }));
        self.acc.len() - 1
    }
    fn floats(&mut self, kind: &str, n: usize, v: &[f32]) -> usize {
        self.raw(kind, 5126, v.len() / n, None, false, &v.iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<_>>())
    }
    fn finish(mut self, mut j: Value) -> Vec<u8> {
        j["asset"] = json!({ "version": "2.0" });
        j["buffers"] = json!([{ "byteLength": self.bin.len() }]);
        j["bufferViews"] = self.views.into();
        j["accessors"] = self.acc.into();
        let mut js = j.to_string().into_bytes();
        js.resize(js.len().next_multiple_of(4), b' ');
        self.bin.resize(self.bin.len().next_multiple_of(4), 0);
        let mut out = b"glTF".to_vec();
        for x in [2, 12 + 8 + js.len() + 8 + self.bin.len(), js.len(), 0x4E4F_534A] {
            out.extend((x as u32).to_le_bytes());
        }
        out.extend(js);
        out.extend((self.bin.len() as u32).to_le_bytes());
        out.extend(0x004E_4942u32.to_le_bytes());
        out.extend(self.bin);
        out
    }
}
/// 2 x 1 m quad in the xy plane, seen from +z
const QUAD: [f32; 12] = [0.0, 0.0, 0.0, 2.0, 0.0, 0.0, 2.0, 1.0, 0.0, 0.0, 1.0, 0.0];

fn sample() -> Vec<u8> {
    let mut f = File::default();
    let pos = f.floats("VEC3", 3, &QUAD);
    let idx = f.raw("SCALAR", 5123, 6, None, false, &[0u16, 1, 2, 0, 2, 3].iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<_>>());
    let idx8 = f.raw("SCALAR", 5121, 6, None, false, &[0, 1, 2, 0, 2, 3]);
    // quantised: 16 bit normalised coordinates
    let uv = f.raw("VEC2", 5123, 4, Some(4), true, &[0u16, 0, 65535, 0, 65535, 65535, 0, 65535].iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<_>>());
    let pane = f.floats("VEC4", 4, &[2.0, 1.0, 0.25, 1.0].repeat(4));
    let office = f.floats("SCALAR", 1, &[7.0; 4]);
    let color = f.raw("VEC4", 5121, 4, None, true, &[255, 128, 0, 255].repeat(4));
    // position and normal interleaved, 24 bytes per vertex
    let mixed: Vec<u8> = QUAD.chunks(3).flat_map(|p| [p[0], p[1], p[2], 0.0, 0.0, 1.0]).flat_map(|x| x.to_le_bytes()).collect();
    let ipos = f.raw("VEC3", 5126, 4, Some(24), false, &mixed);
    let mut n = f.acc[ipos].clone();
    n["byteOffset"] = 12.into();
    f.acc.push(n);
    let inrm = f.acc.len() - 1;
    f.finish(json!({
        "extensionsRequired": ["KHR_mesh_quantization"], "scene": 0, "scenes": [{ "nodes": [0, 2, 4, 6] }],
        "materials": [{ "name": "glass_facade" }, { "name": "unheard_of", "pbrMetallicRoughness": { "baseColorFactor": [0.1, 0.2, 0.3, 1.0] } }],
        "meshes": [
            { "primitives": [{ "attributes": { "POSITION": pos, "TEXCOORD_0": uv, "_PANE": pane, "_OFFICE": office, "COLOR_0": color }, "indices": idx, "material": 0 }] },
            { "primitives": [{ "attributes": { "POSITION": ipos, "NORMAL": inrm }, "indices": idx8, "material": 1 }, { "mode": 1, "attributes": { "POSITION": pos }, "material": 1 }] },
        ],
        "nodes": [
            { "name": "L05/glass", "translation": [0.0, 3.8, 0.0], "children": [1] }, { "mesh": 0, "rotation": [0.0, 0.70710678, 0.0, 0.70710678] },
            { "name": "LOD0", "children": [3] }, { "name": "seat", "mesh": 1, "scale": [-1.0, 1.0, 1.0] },
            { "name": "LOD1", "children": [5] }, { "name": "seat", "mesh": 1 },
            { "name": "L05/box", "mesh": 1, "extras": { "rt": "proxy" } },
        ],
    }))
}

#[test]
fn hierarchy_lods_tags_and_attributes() {
    let mut t = MaterialTable::from_json(r##"{ "glass_facade": { "color": "#ffffff" } }"##).unwrap();
    let nodes = glb::parse(&sample(), &mut t, |n, tag| glb::wanted("LOD0", n, tag)).unwrap();
    assert_eq!(nodes.iter().map(|n| n.name.as_str()).collect::<Vec<_>>(), ["L05/glass", "LOD0"]);
    let (glass, seat) = (&nodes[0].mesh, &nodes[1].mesh);

    // the pane was turned by 90° about y and lifted by one storey
    assert_eq!((glass.tris.len(), glass.panes.len(), t.list[glass.mat[0] as usize].name.as_str()), (2, 1, "glass_facade"));
    let b = glass.bounds();
    assert!((b.lo - vec3(0.0, 3.8, -2.0)).length() < 1e-5 && (b.hi - vec3(0.0, 4.8, 0.0)).length() < 1e-5, "{b:?}");
    let v = &glass.verts[2];
    assert_eq!((v.ext & ((1 << OFFICE_BITS) - 1), v.ext >> OFFICE_BITS, v.uv, v.color), (7, 1, [1.0, 1.0], [255, 128, 0, 255]));
    assert_eq!((glass.panes[0].w, glass.panes[0].h, glass.panes[0].rnd, glass.panes[0].kind), (2.0, 1.0, 0.25, 1));
    // no normals in the file: made from the triangles
    assert!((oct_decode(v.normal) - Vec3::X).length() < 1e-3);

    // mirrored node: winding and normal still point the same way; the line primitive was skipped
    assert_eq!(seat.tris.len(), 2);
    let q = seat.tri(0);
    assert!((q[1] - q[0]).cross(q[2] - q[0]).z > 0.0 && oct_decode(seat.verts[0].normal).z > 0.99 && seat.bounds().lo.x == -2.0);
    // unknown material: neutral stand-in with the colour from the file, and a note for the user
    let m = &t.list[seat.mat[0] as usize];
    assert!((m.avg - vec3(0.1, 0.2, 0.3)).length() < 1e-6 && t.missing == ["unheard_of"], "{:?} {:?}", m.avg, t.missing);

    // everything, including proxies
    let all = glb::parse(&sample(), &mut t, |_, _| true).unwrap();
    assert_eq!(all.iter().map(|n| (n.name.as_str(), n.rt)).collect::<Vec<_>>(), [("L05/glass", RtTag::None), ("LOD0", RtTag::None), ("LOD1", RtTag::None), ("L05/box", RtTag::Proxy)]);
    // architecture stays in parts, furniture becomes one mesh
    let mut s = SceneBuilder::new(t);
    assert_eq!(glb::add_to(&mut s, all, "x").len(), 4);
    let lod = glb::parse(&sample(), &mut s.materials, |n, tag| n.starts_with("LOD") && tag == RtTag::None).unwrap();
    let id = glb::add_to(&mut s, lod, "chair");
    assert_eq!((id.len(), s.mesh(id[0]).tris.len(), s.mesh(id[0]).name.as_str()), (1, 4, "chair"));
}

#[test]
fn broken_files_are_errors_not_crashes() {
    let good = sample();
    let read = |d: &[u8]| glb::parse(d, &mut MaterialTable::default(), |_, _| true);
    assert!(read(&good).is_ok());
    assert!(read(b"").is_err() && read(b"glTF").is_err() && read(b"not a model at all, just text").is_err());
    for n in 0..good.len() {
        let _ = read(&good[..n]); // cut anywhere: any answer but a panic
    }
    let with = |from: &str, to: &str| {
        // same length, so that the chunk sizes stay right
        assert_eq!(from.len(), to.len());
        let at = good.windows(from.len()).position(|w| w == from.as_bytes()).unwrap_or_else(|| panic!("{from}"));
        let mut d = good.clone();
        d[at..at + to.len()].copy_from_slice(to.as_bytes());
        read(&d).err()
    };
    assert!(with("\"count\":6", "\"count\":9").is_some(), "indices beyond the buffer view");
    assert!(with("\"componentType\":5123", "\"componentType\":5199").is_some(), "unknown component type");
    let mut f = File::default();
    let (p, i) = (f.floats("VEC3", 3, &QUAD), f.raw("SCALAR", 5121, 3, None, false, &[0, 1, 9]));
    let e = read(&f.finish(json!({ "nodes": [{ "name": "a", "mesh": 0 }], "meshes": [{ "primitives": [{ "attributes": { "POSITION": p }, "indices": i }] }] })));
    assert!(e.err().unwrap().contains("index out of range"));
    // a damaged element count must not ask for terabytes
    let mut f = File::default();
    let p = f.floats("VEC3", 3, &QUAD);
    f.acc[p]["count"] = 4_000_000_000u64.into();
    assert!(read(&f.finish(json!({ "nodes": [{ "mesh": 0 }], "meshes": [{ "primitives": [{ "attributes": { "POSITION": p } }] }] }))).is_err());
    let e = read(&File::default().finish(json!({ "extensionsRequired": ["EXT_meshopt_compression"] })));
    assert!(e.err().unwrap().contains("uncompressed"));
}

#[test]
fn lightmap_coordinates_survive_merging_and_splitting() {
    let mut b = SceneBuilder::new(MaterialTable::default());
    let (lamp, wall) = (b.materials.add(Material::emitter("led", Vec3::ONE)), b.materials.add(Material::plain("wall", Vec3::splat(0.5), 0.5)));
    // 9 m long lamp (gets split) and a wall, both with coordinates derived from the position; between them a mesh without any
    let quad = |mat, z: f32, uv1: bool| {
        let mut m = Mesh { name: format!("L05/{mat}"), ..Default::default() };
        m.quad(mat, [vec3(0.0, 0.0, z), vec3(9.0, 0.0, z), vec3(9.0, 1.0, z), vec3(0.0, 1.0, z)]);
        if uv1 {
            m.uv1 = m.verts.iter().map(|v| [v.pos[0] / 10.0, v.pos[1] / 10.0]).collect();
        }
        m
    };
    for (m, x) in [(quad(lamp, 0.0, true), 0.0), (quad(wall, 1.0, false), 100.0), (quad(wall, 2.0, true), 200.0)] {
        let id = b.add_mesh(m);
        b.add_instance(id, Affine3A::from_translation(vec3(x, 0.0, 0.0)));
    }
    let s = b.build(BuildOptions::default());
    assert_eq!((s.meshes.len(), s.parts.len()), (1, 3));
    let m = &s.meshes[0];
    assert!(m.tris.len() > 6 && m.uv1.len() == m.verts.len(), "{} triangles", m.tris.len());
    for (k, x0) in [(0, 0.0), (2, 200.0)] {
        let p = &s.parts[k];
        for t in p.first_tri..p.first_tri + p.tris {
            for v in m.tris[t as usize] {
                let (q, uv) = (m.verts[v as usize].pos, m.uv1[v as usize]);
                assert!(((q[0] - x0) / 10.0 - uv[0]).abs() < 1e-5 && (q[1] / 10.0 - uv[1]).abs() < 1e-5, "part {k}: {q:?} {uv:?}");
            }
        }
        assert_eq!(s.part_of(0, p.first_tri).unwrap().name, p.name);
    }
}
