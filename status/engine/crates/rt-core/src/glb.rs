//! Reader for the GLB files of CONTRACT section 4: one binary buffer, triangles, float / integer accessors (including `KHR_mesh_quantization`), node hierarchy,
//! `_OFFICE`, `_PANE`, `COLOR_0`, `TEXCOORD_1`. Meshopt- or Draco-compressed files are rejected with a clear message: use the uncompressed originals.
use crate::glass::Pane;
use crate::material::MaterialTable;
use crate::math::*;
use crate::scene::{Mesh, SceneBuilder, Vertex, OFFICE_BITS};
use serde_json::Value;

/// Value of the node extra `rt` (CONTRACT section 4)
#[derive(Clone, Copy, Debug, PartialEq, Eq, Default)]
pub enum RtTag {
    #[default]
    None,
    Proxy,
    SelfUse,
}

/// One glTF node with geometry; vertices are already in the file's root frame (three.js world orientation)
pub struct Node {
    /// `chunk/part`; the name of the nearest named ancestor if the node itself has none
    pub name: String,
    pub rt: RtTag,
    pub mesh: Mesh,
}

struct Glb<'a> {
    j: Value,
    bin: &'a [u8],
}

fn chunks(data: &[u8]) -> Result<(&[u8], &[u8]), String> {
    let u = |o: usize| data.get(o..o + 4).map(|b| u32::from_le_bytes(b.try_into().unwrap()) as usize);
    if data.get(..4) != Some(b"glTF") || u(4) != Some(2) {
        return Err("not a glTF 2.0 binary file".into());
    }
    let (mut o, mut js, mut bin) = (12, &[][..], &[][..]);
    while let (Some(len), Some(kind)) = (u(o), u(o + 4)) {
        let body = data.get(o + 8..).and_then(|d| d.get(..len)).ok_or("truncated GLB")?;
        match kind {
            0x4E4F_534A => js = body,
            0x004E_4942 => bin = body,
            _ => {}
        }
        o += 8 + len.next_multiple_of(4);
    }
    if js.is_empty() { Err("GLB without JSON chunk".into()) } else { Ok((js, bin)) }
}

impl<'a> Glb<'a> {
    /// Read an accessor as floats (normalised integers become 0..1 / -1..1). Returns (components, values)
    fn floats(&self, id: usize) -> Result<(usize, Vec<f32>), String> {
        let (n, comp, count, norm, base, stride) = self.accessor(id)?;
        let mut out = Vec::with_capacity(n * count);
        for i in 0..count {
            for c in 0..n {
                let size = csize(comp)?;
                let at = base + i * stride + c * size;
                let b = self.bin.get(at..at + size).ok_or("accessor outside the buffer")?;
                out.push(match (comp, norm) {
                    (5126, _) => f32::from_le_bytes(b.try_into().unwrap()),
                    (5121, true) => b[0] as f32 / 255.0,
                    (5121, false) => b[0] as f32,
                    (5123, true) => u16::from_le_bytes([b[0], b[1]]) as f32 / 65535.0,
                    (5123, false) => u16::from_le_bytes([b[0], b[1]]) as f32,
                    (5120, true) => (b[0] as i8 as f32 / 127.0).max(-1.0),
                    (5120, false) => b[0] as i8 as f32,
                    (5122, true) => (i16::from_le_bytes([b[0], b[1]]) as f32 / 32767.0).max(-1.0),
                    (5122, false) => i16::from_le_bytes([b[0], b[1]]) as f32,
                    (5125, _) => u32::from_le_bytes(b.try_into().unwrap()) as f32,
                    _ => return Err(format!("component type {comp}")),
                });
            }
        }
        Ok((n, out))
    }
    fn indices(&self, id: usize) -> Result<Vec<u32>, String> {
        let (_, comp, count, _, base, stride) = self.accessor(id)?;
        let size = csize(comp)?;
        (0..count)
            .map(|i| {
                let b = self.bin.get(base + i * stride..base + i * stride + size).ok_or("indices outside the buffer")?;
                Ok(match size {
                    1 => b[0] as u32,
                    2 => u16::from_le_bytes([b[0], b[1]]) as u32,
                    _ => u32::from_le_bytes(b.try_into().unwrap()),
                })
            })
            .collect()
    }
    #[allow(clippy::type_complexity)]
    fn accessor(&self, id: usize) -> Result<(usize, u64, usize, bool, usize, usize), String> {
        let a = &self.j["accessors"][id];
        let n = match a["type"].as_str().ok_or("bad accessor")? {
            "SCALAR" => 1,
            "VEC2" => 2,
            "VEC3" => 3,
            "VEC4" => 4,
            t => return Err(format!("accessor type {t}")),
        };
        let comp = a["componentType"].as_u64().ok_or("bad accessor")?;
        if a.get("sparse").is_some() {
            return Err("sparse accessors are not supported".into());
        }
        let v = &self.j["bufferViews"][a["bufferView"].as_u64().ok_or("accessor without data")? as usize];
        if v["buffer"].as_u64().unwrap_or(0) != 0 {
            return Err("only the embedded buffer is supported".into());
        }
        if v.is_null() {
            return Err("accessor without data".into());
        }
        let base = v["byteOffset"].as_u64().unwrap_or(0).saturating_add(a["byteOffset"].as_u64().unwrap_or(0));
        let size = n * csize(comp)?;
        let stride = v["byteStride"].as_u64().unwrap_or(size as u64);
        let count = a["count"].as_u64().unwrap_or(0);
        // before anybody allocates memory for a damaged element count
        if count > 0 && (count - 1).saturating_mul(stride.max(1)).saturating_add(base).saturating_add(size as u64) > self.bin.len() as u64 {
            return Err("accessor outside the buffer".into());
        }
        Ok((n, comp, count as usize, a["normalized"].as_bool().unwrap_or(false), base as usize, stride as usize))
    }
}
fn csize(c: u64) -> Result<usize, String> {
    Ok(match c {
        5120 | 5121 => 1,
        5122 | 5123 => 2,
        5125 | 5126 => 4,
        _ => return Err(format!("component type {c}")),
    })
}

fn node_matrix(n: &Value) -> Affine3A {
    let v = |k: &str, d: &[f32]| -> Vec<f32> { n[k].as_array().map_or(d.to_vec(), |a| a.iter().map(|x| x.as_f64().unwrap_or(0.0) as f32).collect()) };
    if n["matrix"].is_array() {
        let m = v("matrix", &[]);
        if m.len() == 16 {
            return Affine3A::from_cols_array(&[m[0], m[1], m[2], m[4], m[5], m[6], m[8], m[9], m[10], m[12], m[13], m[14]]);
        }
    }
    let (t, r, s) = (v("translation", &[0.0; 3]), v("rotation", &[0.0, 0.0, 0.0, 1.0]), v("scale", &[1.0; 3]));
    Affine3A::from_scale_rotation_translation(vec3(s[0], s[1], s[2]), glam::Quat::from_xyzw(r[0], r[1], r[2], r[3]).normalize(), vec3(t[0], t[1], t[2]))
}

/// Standard choice of nodes: no proxies, and of nodes called `LOD<n>` (furniture, plants) only the requested one
pub fn wanted(lod: &str, name: &str, tag: RtTag) -> bool {
    tag != RtTag::Proxy && (!name.starts_with("LOD") || name.strip_prefix(lod).is_some_and(|r| r.is_empty() || r.starts_with('/')))
}
/// Add parsed nodes to a scene, returns mesh numbers. Architecture (`chunk/part` names) keeps one mesh per part for picking and baking, anything else becomes
/// a single mesh, which keeps instances cheap.
pub fn add_to(b: &mut SceneBuilder, nodes: Vec<Node>, name: &str) -> Vec<u32> {
    if nodes.iter().any(|n| n.name.contains('/')) {
        return nodes.into_iter().map(|n| b.add_mesh(Mesh { name: n.name, ..n.mesh })).collect();
    }
    let mut all = Mesh { name: name.into(), ..Default::default() };
    nodes.iter().for_each(|n| all.append(&n.mesh, &Affine3A::IDENTITY, 0));
    if all.tris.is_empty() { vec![] } else { vec![b.add_mesh(all)] }
}

/// Parse a GLB. `want(name, tag)` selects nodes (e.g. one LOD, no proxies) before their geometry is decoded.
pub fn parse(data: &[u8], mats: &mut MaterialTable, want: impl Fn(&str, RtTag) -> bool) -> Result<Vec<Node>, String> {
    let (js, bin) = chunks(data)?;
    let g = Glb { j: serde_json::from_slice(js).map_err(|e| format!("GLB JSON: {e}"))?, bin };
    for e in g.j["extensionsRequired"].as_array().into_iter().flatten().filter_map(|v| v.as_str()) {
        if e.contains("meshopt") || e.contains("draco") {
            return Err(format!("compressed GLB ({e}): use the uncompressed original"));
        }
    }
    let mat: Vec<(String, Option<Vec3>)> = g.j["materials"].as_array().map_or(vec![], |a| {
        a.iter()
            .map(|m| {
                let c = m["pbrMetallicRoughness"]["baseColorFactor"].as_array().map(|c| vec3(c[0].as_f64().unwrap_or(0.5) as f32, c[1].as_f64().unwrap_or(0.5) as f32, c[2].as_f64().unwrap_or(0.5) as f32));
                (m["name"].as_str().unwrap_or("default").to_string(), c)
            })
            .collect()
    });
    let mut out = vec![];
    let nodes = g.j["nodes"].as_array().cloned().unwrap_or_default();
    let roots: Vec<usize> = match g.j["scenes"][g.j["scene"].as_u64().unwrap_or(0) as usize]["nodes"].as_array() {
        Some(a) => a.iter().filter_map(|x| x.as_u64()).map(|x| x as usize).collect(),
        None => (0..nodes.len()).collect(),
    };
    let mut todo: Vec<(usize, Affine3A, String, RtTag, usize)> = roots.into_iter().rev().map(|i| (i, Affine3A::IDENTITY, String::new(), RtTag::None, 0)).collect();
    while let Some((i, parent, pname, ptag, depth)) = todo.pop() {
        let Some(n) = nodes.get(i) else { continue };
        if depth > 64 {
            return Err("node hierarchy too deep".into());
        }
        let m = parent * node_matrix(n);
        let own = n["name"].as_str().unwrap_or("");
        // children of `LOD0`, `L05/walls` … belong to that part
        let name = if own.is_empty() || (pname.contains('/') || pname.starts_with("LOD")) && !own.contains('/') && !own.starts_with("LOD") { pname.clone() } else { own.to_string() };
        let tag = match n["extras"]["rt"].as_str() {
            Some("proxy") => RtTag::Proxy,
            Some("self") => RtTag::SelfUse,
            _ => ptag,
        };
        for c in n["children"].as_array().into_iter().flatten().rev().filter_map(|x| x.as_u64()) {
            todo.push((c as usize, m, name.clone(), tag, depth + 1));
        }
        let Some(mi) = n["mesh"].as_u64() else { continue };
        if !want(&name, tag) {
            continue;
        }
        let mut mesh = Mesh { name: name.clone(), ..Default::default() };
        for p in g.j["meshes"][mi as usize]["primitives"].as_array().into_iter().flatten() {
            if p["mode"].as_u64().unwrap_or(4) != 4 {
                continue; // lines and points
            }
            let (mn, mc) = p["material"].as_u64().and_then(|k| mat.get(k as usize).cloned()).unwrap_or(("default".into(), None));
            let id = mats.resolve(&mn, mc);
            read_primitive(&g, &p["attributes"], p["indices"].as_u64(), id, &m, &mut mesh).map_err(|e| format!("{name}: {e}"))?;
        }
        if !mesh.tris.is_empty() {
            out.push(Node { name, rt: tag, mesh });
        }
    }
    Ok(out)
}

fn read_primitive(g: &Glb, at: &Value, idx: Option<u64>, mat: u16, m: &Affine3A, out: &mut Mesh) -> Result<(), String> {
    let get = |k: &str| at[k].as_u64().map(|i| g.floats(i as usize)).transpose();
    let (pn, p) = get("POSITION")?.ok_or("primitive without POSITION")?;
    if pn != 3 {
        return Err("POSITION is not VEC3".into());
    }
    let count = p.len() / 3;
    let checked = |a: Option<(usize, Vec<f32>)>, min: usize| a.filter(|(n, v)| *n >= min && v.len() == n * count);
    let (nrm, uv, uv1, col, off, pane) = (checked(get("NORMAL")?, 3), checked(get("TEXCOORD_0")?, 2), checked(get("TEXCOORD_1")?, 2), checked(get("COLOR_0")?, 3), checked(get("_OFFICE")?, 1), checked(get("_PANE")?, 4));
    let mut tris: Vec<[u32; 3]> = match idx {
        Some(i) => g.indices(i as usize)?.chunks_exact(3).map(|c| [c[0], c[1], c[2]]).collect(),
        None => (0..count as u32 / 3).map(|i| [3 * i, 3 * i + 1, 3 * i + 2]).collect(),
    };
    if tris.iter().flatten().any(|&i| i as usize >= count) {
        return Err("index out of range".into());
    }
    if m.matrix3.determinant() < 0.0 {
        tris.iter_mut().for_each(|t| t.swap(1, 2)); // mirrored node: keep the winding outward
    }
    let base = out.verts.len() as u32;
    let nm = Mat3::from(m.matrix3).inverse().transpose();
    let mut smooth = vec![Vec3::ZERO; if nrm.is_none() { count } else { 0 }];
    if nrm.is_none() {
        for t in &tris {
            let q = t.map(|i| Vec3::from_slice(&p[i as usize * 3..]));
            let n = (q[1] - q[0]).cross(q[2] - q[0]);
            t.iter().for_each(|&i| smooth[i as usize] += n);
        }
    }
    let mut last = (u32::MAX, [0u32; 4]);
    for i in 0..count {
        let f = |a: &Option<(usize, Vec<f32>)>, c: usize, d: f32| a.as_ref().map_or(d, |(n, v)| if c < *n { v[i * n + c] } else { d });
        let n = nm * if nrm.is_some() { vec3(f(&nrm, 0, 0.0), f(&nrm, 1, 0.0), f(&nrm, 2, 1.0)) } else { smooth[i] };
        let office = (f(&off, 0, 0.0) + 0.5).max(0.0) as u32 & ((1 << OFFICE_BITS) - 1);
        let mut ext = office;
        if let Some((_, v)) = &pane {
            let q: [f32; 4] = v[i * 4..i * 4 + 4].try_into().unwrap();
            let key = q.map(f32::to_bits);
            if last.0 == u32::MAX || last.1 != key {
                last = (out.panes.len() as u32, key);
                out.panes.push(Pane { w: q[0], h: q[1], rnd: q[2], kind: (q[3] + 0.5).clamp(0.0, 255.0) as u8 });
            }
            ext |= (last.0 + 1) << OFFICE_BITS;
        }
        let c = |k: usize| (f(&col, k, 1.0).clamp(0.0, 1.0) * 255.0 + 0.5) as u8;
        out.verts.push(Vertex { pos: m.transform_point3(Vec3::from_slice(&p[i * 3..])).into(), normal: oct_encode(n.normalize_or(Vec3::Y)), uv: [f(&uv, 0, 0.0), f(&uv, 1, 0.0)], color: [c(0), c(1), c(2), c(3)], ext });
        if uv1.is_some() || !out.uv1.is_empty() {
            out.uv1.resize(base as usize + i, crate::scene::NO_CHART);
            out.uv1.push([f(&uv1, 0, 1.0), f(&uv1, 1, 1.0)]);
        }
    }
    out.tris.extend(tris.iter().map(|t| t.map(|i| i + base)));
    out.mat.resize(out.tris.len(), mat);
    Ok(())
}
