//! Two-level bounding volume hierarchy: binned-SAH build, N-wide SIMD nodes, watertight triangle packs, instances.
pub mod build;
pub mod wide;
pub use build::{BuildCfg, Bvh2, Node2, PrimRef};
pub use wide::{BlasCfg, Filter, Hit, Opaque, Prep, NON_OPAQUE};

use crate::math::{Aabb, Affine3A, Vec3};
// Node and pack width per target (measured with `rt-bake bench`: packs of 8 beat packs of 4 by 5-10 % in path tracing).
#[cfg(target_feature = "avx2")]
mod width {
    pub const N: usize = 8;
    pub const W: usize = 8;
    pub type V = crate::simd::F32x8;
    pub type T = crate::simd::F32x8;
}
#[cfg(not(target_feature = "avx2"))]
mod width {
    pub const N: usize = 4;
    pub const W: usize = 4;
    pub type V = crate::simd::F32x4;
    pub type T = crate::simd::F32x4;
}
/// Node and pack width of `Blas`, and the SIMD types that go with them: `blas.closest::<V, T>(…)`
pub use width::{N, T, V, W};
pub type Blas = wide::Blas<N, W>;

#[derive(Clone, Copy, Debug)]
pub struct Ray {
    pub org: Vec3,
    pub dir: Vec3,
    pub tmin: f32,
    pub tmax: f32,
}
impl Ray {
    #[inline(always)]
    pub fn new(org: Vec3, dir: Vec3) -> Self {
        Ray { org, dir, tmin: 0.0, tmax: f32::INFINITY }
    }
    #[inline(always)]
    pub fn segment(org: Vec3, dir: Vec3, tmax: f32) -> Self {
        Ray { org, dir, tmin: 0.0, tmax }
    }
}

/// What the TLAS needs to know about an instance
#[derive(Clone, Copy, Debug)]
pub struct InstRef {
    /// world -> object
    pub inv: Affine3A,
    pub blas: u32,
    pub identity: bool,
}

/// TLAS leaf entry: an instance, entered at some node of its BLAS
#[derive(Clone, Copy, Debug)]
struct Entry {
    inst: u32,
    root: u32,
}

/// Top level: instances of bottom-level hierarchies. Large instances are entered at several of their inner nodes ("re-braiding"),
/// so overlapping big meshes (floors, façades, site) do not force a ray to start every one of them at its root.
#[derive(Clone, Debug, Default)]
pub struct Tlas {
    tree: wide::Wide<N>,
    entries: Vec<Entry>,
}

impl Tlas {
    pub fn build(insts: &[InstRef], xf: &[Affine3A], blas: &[Blas]) -> Tlas {
        // (world box, instance, entry node)
        let mut open: Vec<(Aabb, Entry)> = Vec::with_capacity(insts.len() * 2);
        for (i, inst) in insts.iter().enumerate() {
            let b = &blas[inst.blas as usize].tree;
            if b.root != wide::EMPTY {
                open.push((if inst.identity { b.bounds } else { b.bounds.transformed(&xf[i]) }, Entry { inst: i as u32, root: b.root }));
            }
        }
        let scene = open.iter().fold(Aabb::EMPTY, |a, b| a.union(b.0));
        // open the largest entries first until the budget is used or everything left is small
        let budget = (open.len() * 2).max(open.len() + 512);
        let limit = scene.area() * 1e-3;
        let mut heap: std::collections::BinaryHeap<(u32, usize)> = open.iter().enumerate().map(|(i, e)| (e.0.area().to_bits(), i)).collect();
        while open.len() + N <= budget {
            let Some((a, i)) = heap.pop() else { break };
            if f32::from_bits(a) <= limit {
                break;
            }
            let e = open[i].1;
            if e.root & wide::LEAF != 0 || (open.len() == 1 && insts[e.inst as usize].identity) {
                continue; // a leaf cannot be opened; a single untransformed mesh is best entered at its own root
            }
            let inst = &insts[e.inst as usize];
            let node = &blas[inst.blas as usize].tree.nodes[e.root as usize];
            let mut first = true;
            for c in 0..N {
                if node.child[c] == wide::EMPTY {
                    continue;
                }
                let bb = Aabb::new(Vec3::new(node.b[0][c], node.b[2][c], node.b[4][c]), Vec3::new(node.b[1][c], node.b[3][c], node.b[5][c]));
                let bb = if inst.identity { bb } else { bb.transformed(&xf[e.inst as usize]) };
                let e = (bb, Entry { inst: e.inst, root: node.child[c] });
                let at = if first { open[i] = e; i } else { open.push(e); open.len() - 1 };
                first = false;
                heap.push((bb.area().to_bits(), at));
            }
        }
        let mut refs: Vec<PrimRef> = open.iter().enumerate().map(|(i, e)| PrimRef::new(e.0, i as u32)).collect();
        // entering an instance costs about as much as two node visits
        let b2 = Bvh2::build(&mut refs, BuildCfg { leaf_max: 1, lanes: 1, node_cost: 0.5 });
        let mut entries = Vec::with_capacity(open.len());
        let tree = wide::Wide::collapse(&b2, |ids| {
            let first = entries.len() as u32;
            entries.extend(ids.iter().map(|&i| open[i as usize].1));
            (first, ids.len() as u32)
        });
        Tlas { tree, entries }
    }
    pub fn bounds(&self) -> Aabb {
        self.tree.bounds
    }
    pub fn entry_count(&self) -> usize {
        self.entries.len()
    }

    #[inline(always)]
    pub fn closest(&self, insts: &[InstRef], blas: &[Blas], ray: &Ray, f: &mut impl Filter) -> Hit {
        let r = Prep::new(ray.org, ray.dir, ray.tmin);
        let mut hit = Hit::new(ray.tmax);
        unsafe {
            walk::<V, N>(&self.tree.nodes, self.tree.root, &r, &mut { ray.tmax }, |leaf, tmax| {
                for i in wide::leaf_range(leaf) {
                    let e = self.entries.get_unchecked(i);
                    let inst = insts.get_unchecked(e.inst as usize);
                    let b = blas.get_unchecked(inst.blas as usize);
                    if inst.identity {
                        b.closest::<V, T>(&r, e.root, e.inst, &mut hit, f);
                    } else {
                        let l = local(inst, ray);
                        b.closest::<V, T>(&l, e.root, e.inst, &mut hit, f);
                    }
                    *tmax = hit.t;
                }
                false
            });
        }
        hit
    }
    /// Is there an accepted hit in `(tmin, tmax)`? With a filter that never accepts, all non-opaque surfaces along the segment are visited once each.
    #[inline(always)]
    pub fn any(&self, insts: &[InstRef], blas: &[Blas], ray: &Ray, f: &mut impl Filter) -> bool {
        let r = Prep::new(ray.org, ray.dir, ray.tmin);
        unsafe {
            walk::<V, N>(&self.tree.nodes, self.tree.root, &r, &mut { ray.tmax }, |leaf, tmax| {
                for i in wide::leaf_range(leaf) {
                    let e = self.entries.get_unchecked(i);
                    let inst = insts.get_unchecked(e.inst as usize);
                    let b = blas.get_unchecked(inst.blas as usize);
                    let l = if inst.identity { r } else { local(inst, ray) };
                    if b.any::<V, T>(&l, e.root, e.inst, *tmax, f) {
                        return true;
                    }
                }
                false
            })
        }
    }
}
use wide::walk;

/// Ray in object space. The direction keeps its length, so distances stay in world units.
#[inline(always)]
fn local(i: &InstRef, r: &Ray) -> Prep {
    Prep::new(i.inv.transform_point3(r.org), i.inv.transform_vector3(r.dir), r.tmin)
}
