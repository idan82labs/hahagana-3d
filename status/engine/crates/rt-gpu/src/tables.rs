//! Everything small, in one array of vec4: materials, glass, lamps, sky, tables of the surface model. `Tables::at` tells the shaders where each part starts.
use crate::geometry::Geometry;
use rt_core::bsdf::{ggx_albedo, sheen_albedo, MIN_ROUGH};
use rt_core::glass::Glass;
use rt_core::light::{Lights, LEAF, N, NONE};
use rt_core::material::Material;
use rt_core::math::*;
use rt_core::scene::{Facade, Mesh, Scene, SceneBuilder, BuildOptions, CLOSED};
use rt_core::sky::Env;

/// Parts of the table in the order of `Tables::at`
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
#[repr(usize)]
pub enum Part {
    /// 32 x 32: three directional albedos of the microfacet lobe, one of the sheen
    Lobes,
    /// eight vec4 per material row
    Rows,
    /// five vec4 per kind of glass
    Glass,
    Insts,
    Entries,
    Panes,
    /// façades that mirror the sun: normal, kind of glass
    Mirrors,
    /// one vec4 per office: tint of its lamps times the dimmer, dimmer
    Dim,
    LightNodes,
    Lights,
    /// one number per lamp triangle of every instance: light + 1, 0 = off
    LightSlots,
    /// sampling of the sky: marginal and conditional distribution
    Env,
    Count,
}
pub const PARTS: usize = Part::Count as usize;

#[derive(Default)]
pub struct Tables {
    pub data: Vec<[u32; 4]>,
    /// first vec4 of every part
    pub at: [u32; PARTS],
    /// room of every part in vec4
    pub room: [u32; PARTS],
    /// lamps shine as the real-time renderer draws them, see `shine`
    pub app: bool,
}
impl Tables {
    fn part(&mut self, p: Part, room: usize) -> &mut [[u32; 4]] {
        let at = self.data.len();
        (self.at[p as usize], self.room[p as usize]) = (at as u32, room as u32);
        self.data.resize(at + room, [0; 4]);
        &mut self.data[at..]
    }
    pub fn get(&mut self, p: Part) -> &mut [[u32; 4]] {
        let (at, n) = (self.at[p as usize] as usize, self.room[p as usize] as usize);
        &mut self.data[at..at + n]
    }
}
fn f4(a: f32, b: f32, c: f32, d: f32) -> [u32; 4] {
    [a.to_bits(), b.to_bits(), c.to_bits(), d.to_bits()]
}
fn v4(v: Vec3, w: f32) -> [u32; 4] {
    f4(v.x, v.y, v.z, w)
}
fn floats(p: &mut [[u32; 4]]) -> &mut [f32] {
    bytemuck::cast_slice_mut(p)
}

/// Pictures of a texture set as the page has laid them out: handle 0 = none, else 1 + layer | array << 12; means of the colour's luminance and of the roughness
#[derive(Clone, Copy, Default)]
pub struct Pictures {
    pub albedo: u32,
    pub normal: u32,
    pub arh: u32,
    pub luminance: f32,
    pub rough: f32,
}

/// Only the lamps of a scene, triangle for triangle in the same order
pub struct Lamps {
    pub scene: Scene,
    pub total: u32,
}
impl Lamps {
    pub fn new(s: &Scene) -> Lamps {
        let mut b = SceneBuilder::new(s.materials.clone());
        for m in &s.meshes {
            let mut q = Mesh { panes: vec![], ..Default::default() };
            for (t, &mat) in m.tris.iter().zip(&m.mat) {
                if s.materials.list[(mat & !CLOSED) as usize].is_emissive() {
                    let k = q.verts.len() as u32;
                    q.verts.extend(t.map(|v| m.verts[v as usize]));
                    q.tris.push([k, k + 1, k + 2]);
                    q.mat.push(mat & !CLOSED);
                }
            }
            b.add_mesh(q);
        }
        s.insts.iter().for_each(|i| { b.push(*i); });
        let scene = b.build(BuildOptions { merge: false, accel: false, emitter_edge: 0.0, ..Default::default() });
        let total = scene.insts.iter().map(|i| scene.meshes[i.mesh as usize].tris.len() as u32).sum();
        Lamps { scene, total }
    }
}

/// How a lamp gathers its light as the shaders expect it: `Material::beam`, negative for the lamps of rooms, shops and common areas of the real-time renderer (uber_light.glsl.js, "emission"): opal glass that is
/// darker towards the rim, or a beam with a rest of stray light
fn shine(app: bool, channel: u8, beam: f32) -> f32 {
    if app && matches!(channel, 0 | 1 | 5) { -beam } else { beam }
}
fn row(m: &Material, glass: u32, p: &Pictures, app: bool) -> [[u32; 4]; 8] {
    [
        v4(m.color, m.rough),
        v4(m.avg, m.rough_tex),
        v4(m.emit, shine(app, m.channel, m.beam)),
        f4(m.metal, m.spec, m.normal, m.coat),
        f4(m.coat_rough, m.sheen, m.translucency, m.alpha_test),
        f4(m.tile, m.macro_color, m.macro_rough, m.puddle),
        [m.flags | (m.channel as u32) << 16, glass, p.albedo, p.normal],
        [p.arh, p.luminance.to_bits(), p.rough.to_bits(), 0],
    ]
}
fn glass(g: &Glass) -> [[u32; 4]; 5] {
    [v4(g.r_front, g.ghost), v4(g.r_back, g.tilt), v4(g.t, g.bow), v4(g.backing, g.wave), f4(g.coated as u32 as f32, g.mark as f32, 0.0, 0.0)]
}

impl Tables {
    /// Everything that stays when time and lamps change. `pictures(row)`: textures of a material
    pub fn new(s: &Scene, g: &mut Geometry, lamps: &Lamps, offices: usize, app: bool, pictures: &dyn Fn(&Material) -> Pictures) -> Tables {
        let mut t = Tables { app, ..Default::default() };
        // directional albedos at the nodes of rt-core's tables
        for (i, o) in t.part(Part::Lobes, 1024).iter_mut().enumerate() {
            let c = sq(((i % 32) as f32 + 0.02) / 31.02).clamp(1e-4, 1.0);
            let y = (i / 32) as f32 / 31.0;
            let rough = lerp(MIN_ROUGH * 0.5, 1.0, y);
            let (d, m) = (ggx_albedo(c, rough, 0.0), ggx_albedo(c, rough, 1.0));
            *o = f4(d.0 + d.1, d.1, m.1, sheen_albedo(c, lerp(0.3, 1.0, y)));
        }
        let list = &s.materials.list;
        let mut kinds: Vec<Glass> = vec![];
        let which: Vec<u32> = list.iter().map(|m| m.glass.map_or(0, |g| { let k = kinds.iter().position(|q| *q == g).unwrap_or_else(|| { kinds.push(g); kinds.len() - 1 }); k as u32 + 1 })).collect();
        for (o, (m, &k)) in t.part(Part::Rows, 8 * list.len()).chunks_exact_mut(8).zip(list.iter().zip(&which)) {
            o.copy_from_slice(&row(m, k, &pictures(m), app));
        }
        let find = |f: &Facade| kinds.iter().position(|q| q.r_front == f.glass.r_front).unwrap_or(0) as u32;
        let mirrors: Vec<[u32; 4]> = s.mirrors.iter().map(|f| { let mut v = v4(f.normal, 0.0); v[3] = find(f); v }).collect();
        t.part(Part::Glass, 5 * kinds.len()).chunks_exact_mut(5).zip(&kinds).for_each(|(o, g)| o.copy_from_slice(&glass(g)));
        t.part(Part::Insts, 7 * g.insts.len()).copy_from_slice(bytemuck::cast_slice(&std::mem::take(&mut g.insts)));
        t.part(Part::Entries, 4 * g.entries.len()).copy_from_slice(bytemuck::cast_slice(&std::mem::take(&mut g.entries)));
        t.part(Part::Panes, g.panes.len()).copy_from_slice(bytemuck::cast_slice(&std::mem::take(&mut g.panes)));
        t.part(Part::Mirrors, 8)[..mirrors.len()].copy_from_slice(&mirrors);
        t.part(Part::Dim, offices.max(1));
        let n = lamps.total as usize;
        // every node but the root has at least two children: never more nodes than lamps
        t.part(Part::LightNodes, 11 * (n + 1));
        t.part(Part::Lights, 6 * n);
        t.part(Part::LightSlots, n.div_ceil(4) + 1);
        t.part(Part::Env, 33 + (128 * 257usize).div_ceil(4));
        t
    }
    /// `tint`: colour of the lamps of every office, three numbers each, may be empty; `screens`: colour of the monitors
    pub fn set_lamps(&mut self, l: &Lights, dim: &[f32], tint: &[f32], screens: Vec3) {
        const { assert!(N == 4, "the shaders expect nodes with four children") };
        let app = self.app;
        let colour = |i: usize| tint.get(3 * i..3 * i + 3).map_or(Vec3::ONE, |t| vec3(t[0], t[1], t[2]));
        for (i, o) in self.get(Part::Dim).iter_mut().enumerate() {
            let k = dim.get(i).copied().unwrap_or(1.0);
            *o = v4(colour(i) * k, k);
        }
        let nodes = self.get(Part::LightNodes);
        assert!(l.nodes.len() * 11 <= nodes.len(), "light tree larger than expected");
        nodes.fill([0; 4]);
        for (o, n) in nodes.chunks_exact_mut(11).zip(&l.nodes) {
            let q = |a: &[f32; N]| -> [u32; 4] { std::array::from_fn(|i| a[i].to_bits()) };
            let child: [u32; 4] = std::array::from_fn(|i| n.child[i]);
            o.copy_from_slice(&[q(&n.c[0]), q(&n.c[1]), q(&n.c[2]), q(&n.r2), q(&n.axis[0]), q(&n.axis[1]), q(&n.axis[2]), q(&n.cos_o), q(&n.sin_o), q(&n.phi), child]);
        }
        const { assert!(LEAF == 1 << 31 && NONE == u32::MAX) };
        for (o, (q, &tr)) in self.get(Part::Lights).chunks_exact_mut(6).zip(l.list.iter().zip(&l.trail)) {
            let c = match q.channel { 0 => colour(q.office as usize), 6 => screens, _ => Vec3::ONE };
            o.copy_from_slice(&[v4(q.p, q.area), v4(q.e1, shine(app, q.channel, q.beam)), v4(q.e2, q.two_sided as u32 as f32), v4(q.n, 0.0), v4(q.radiance * c, 0.0), [tr as u32, (tr >> 32) as u32, q.office as u32 | (q.channel as u32) << 16, 0]]);
        }
        let slots: &mut [u32] = bytemuck::cast_slice_mut(self.get(Part::LightSlots));
        slots.fill(0);
        slots[..l.slot.len()].copy_from_slice(&l.slot);
    }
    pub fn set_env(&mut self, e: &Env) {
        let o = floats(self.get(Part::Env));
        o[..129].copy_from_slice(&e.marginal);
        o[132..132 + e.conditional.len()].copy_from_slice(&e.conditional);
    }
}
