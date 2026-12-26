//! Everything small, in one array of vec4: materials, glass, lamps, sky, tables of the surface model. `Tables::at` tells the shaders where each part starts.
use crate::geometry::{Geometry, Wall};
use rt_core::bsdf::{ggx_albedo, sheen_albedo, MIN_ROUGH};
use rt_core::glass::Glass;
use rt_core::light::{Light, Lights, LEAF, N, NONE};
use rt_core::material::{flag, Material};
use rt_core::math::*;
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
    /// end of what stays when the light changes
    fixed: usize,
    env: Vec<f32>,
}
/// Light of the moment
pub struct Dimmers<'a> {
    pub channels: [f32; 8],
    pub offices: &'a [f32],
    /// colour of the lamps of every office, three numbers each, may be empty
    pub tint: &'a [f32],
    /// colour of the monitors
    pub screens: Vec3,
    /// so many lamps get a place in the list, those that matter most as seen from `eye`. The others shine as well, but paths find them only by chance
    pub most: usize,
    pub eye: Vec3,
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

/// Pictures of a texture set as the page has laid them out: handle 0 = none, else 1 + layer | array << 12; means of the colour's luminance and of the roughness; mask: which texels are solid (src/gpu/masks.js), 0 = all
#[derive(Clone, Copy, Default)]
pub struct Pictures {
    pub albedo: u32,
    pub normal: u32,
    pub arh: u32,
    pub luminance: f32,
    pub rough: f32,
    pub mask: u32,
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
        [p.arh, p.luminance.to_bits(), p.rough.to_bits(), p.mask],
    ]
}
fn glass(g: &Glass) -> [[u32; 4]; 5] {
    [v4(g.r_front, g.ghost), v4(g.r_back, g.tilt), v4(g.t, g.bow), v4(g.backing, g.wave), f4(g.coated as u32 as f32, g.mark as f32, 0.0, 0.0)]
}

impl Tables {
    /// Everything that stays when time and lamps change. `pictures(row)`: textures of a material
    pub fn new(list: &[Material], g: &mut Geometry, offices: usize, app: bool, pictures: &dyn Fn(&Material) -> Pictures) -> Tables {
        let mut t = Tables { app, ..Default::default() };
        // directional albedos at the nodes of rt-core's tables
        for (i, o) in t.part(Part::Lobes, 1024).iter_mut().enumerate() {
            let c = sq(((i % 32) as f32 + 0.02) / 31.02).clamp(1e-4, 1.0);
            let y = (i / 32) as f32 / 31.0;
            let rough = lerp(MIN_ROUGH * 0.5, 1.0, y);
            let (d, m) = (ggx_albedo(c, rough, 0.0), ggx_albedo(c, rough, 1.0));
            *o = f4(d.0 + d.1, d.1, m.1, sheen_albedo(c, lerp(0.3, 1.0, y)));
        }
        let mut kinds: Vec<Glass> = vec![];
        let which: Vec<u32> = list.iter().map(|m| m.glass.map_or(0, |g| { let k = kinds.iter().position(|q| *q == g).unwrap_or_else(|| { kinds.push(g); kinds.len() - 1 }); k as u32 + 1 })).collect();
        for (o, (m, &k)) in t.part(Part::Rows, 8 * list.len()).chunks_exact_mut(8).zip(list.iter().zip(&which)) {
            o.copy_from_slice(&row(m, k, &pictures(m), app));
        }
        let find = |f: &Wall| kinds.iter().position(|q| q.r_front == f.glass.r_front).unwrap_or(0) as u32;
        let mirrors: Vec<[u32; 4]> = g.mirrors.iter().map(|f| { let mut v = v4(f.normal, 0.0); v[3] = find(f); v }).collect();
        t.part(Part::Glass, 5 * kinds.len()).chunks_exact_mut(5).zip(&kinds).for_each(|(o, g)| o.copy_from_slice(&glass(g)));
        t.part(Part::Insts, 7 * g.insts.len()).copy_from_slice(bytemuck::cast_slice(&std::mem::take(&mut g.insts)));
        t.part(Part::Entries, 4 * g.entries.len()).copy_from_slice(bytemuck::cast_slice(&std::mem::take(&mut g.entries)));
        t.part(Part::Panes, g.panes.len()).copy_from_slice(bytemuck::cast_slice(&std::mem::take(&mut g.panes)));
        t.part(Part::Mirrors, 8)[..mirrors.len()].copy_from_slice(&mirrors);
        t.part(Part::Dim, offices.max(1));
        t.fixed = t.data.len();
        t.env = vec![0.0; 132 + 128 * 257];
        t
    }
    /// Lists of the lamps and their tree. Returns how many there are and the light they give
    pub fn set_lamps(&mut self, g: &Geometry, list: &[Material], d: &Dimmers) -> (usize, f32) {
        const { assert!(N == 4, "the shaders expect nodes with four children") };
        let app = self.app;
        let colour = |i: usize| d.tint.get(3 * i..3 * i + 3).map_or(Vec3::ONE, |t| vec3(t[0], t[1], t[2]));
        for (i, o) in self.get(Part::Dim).iter_mut().enumerate() {
            let k = d.offices.get(i).copied().unwrap_or(1.0);
            *o = v4(colour(i) * k, k);
        }
        let (mut all, mut place) = (vec![], vec![]);
        let mut slots = 0u32;
        for i in 0..g.copies.len() {
            let (tris, inst) = g.lamps_of(i);
            let flip = inst.xf.matrix3.determinant() < 0.0;
            for t in tris {
                let m = &list[t.mat as usize];
                let office = if inst.office != 0 { inst.office } else { t.office };
                let radiance = m.emit * d.channels[m.channel as usize & 7] * if m.channel == 0 { d.offices.get(office as usize).copied().unwrap_or(1.0) } else { 1.0 };
                let q = t.p.map(|p| inst.xf.transform_point3(p));
                let (mut e1, mut e2) = (q[1] - q[0], q[2] - q[0]);
                if flip {
                    std::mem::swap(&mut e1, &mut e2);
                }
                let c = e1.cross(e2);
                if c.length_squared() > 1e-20 && luminance(radiance) > 0.0 {
                    all.push(Light { p: q[0], e1, e2, n: c.normalize(), area: 0.5 * c.length(), radiance, beam: m.beam, two_sided: m.flags & flag::TWO_SIDED != 0, channel: m.channel, office });
                    place.push(slots);
                }
                slots += 1;
            }
        }
        if all.len() > d.most {
            let mut w: Vec<(f32, u32)> = all.iter().enumerate().map(|(i, l)| (l.flux() / (l.p + (l.e1 + l.e2) / 3.0).distance_squared(d.eye).max(9.0), i as u32)).collect();
            w.select_nth_unstable_by(d.most, |a, b| b.0.total_cmp(&a.0));
            let mut keep: Vec<u32> = w[..d.most].iter().map(|x| x.1).collect();
            drop(w);
            keep.sort_unstable();
            for (to, &from) in keep.iter().enumerate() {
                (all[to], place[to]) = (all[from as usize], place[from as usize]);
            }
            all.truncate(d.most);
        }
        let l = Lights::from_list(all);
        self.data.truncate(self.fixed);
        let nodes = self.part(Part::LightNodes, 11 * l.nodes.len().max(1));
        for (o, n) in nodes.chunks_exact_mut(11).zip(&l.nodes) {
            let q = |a: &[f32; N]| -> [u32; 4] { std::array::from_fn(|i| a[i].to_bits()) };
            let child: [u32; 4] = std::array::from_fn(|i| n.child[i]);
            o.copy_from_slice(&[q(&n.c[0]), q(&n.c[1]), q(&n.c[2]), q(&n.r2), q(&n.axis[0]), q(&n.axis[1]), q(&n.axis[2]), q(&n.cos_o), q(&n.sin_o), q(&n.phi), child]);
        }
        const { assert!(LEAF == 1 << 31 && NONE == u32::MAX) };
        for (o, (q, &tr)) in self.part(Part::Lights, 6 * l.list.len()).chunks_exact_mut(6).zip(l.list.iter().zip(&l.trail)) {
            let c = match q.channel { 0 => colour(q.office as usize), 6 => d.screens, _ => Vec3::ONE };
            o.copy_from_slice(&[v4(q.p, q.area), v4(q.e1, shine(app, q.channel, q.beam)), v4(q.e2, q.two_sided as u32 as f32), v4(q.n, 0.0), v4(q.radiance * c, 0.0), [tr as u32, (tr >> 32) as u32, q.office as u32 | (q.channel as u32) << 16, 0]]);
        }
        let s: &mut [u32] = bytemuck::cast_slice_mut(self.part(Part::LightSlots, slots.div_ceil(4) as usize + 1));
        place.iter().enumerate().for_each(|(i, &p)| s[p as usize] = i as u32 + 1);
        let env = std::mem::take(&mut self.env);
        floats(self.part(Part::Env, env.len().div_ceil(4)))[..env.len()].copy_from_slice(&env);
        self.env = env;
        (l.list.len(), l.flux)
    }
    pub fn set_env(&mut self, e: &Env) {
        self.env[..129].copy_from_slice(&e.marginal);
        self.env[132..132 + e.conditional.len()].copy_from_slice(&e.conditional);
        if self.room[Part::Env as usize] > 0 {
            let env = std::mem::take(&mut self.env);
            floats(self.get(Part::Env))[..env.len()].copy_from_slice(&env);
            self.env = env;
        }
    }
}
