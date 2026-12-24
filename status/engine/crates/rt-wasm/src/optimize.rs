//! Better binary trees after the fact (insertion-based optimisation, Bittner et al. 2013): take a subtree out, look for the place where it adds the least
//! surface, put it back there. Large nodes first, because their surface is what rays pay for.
use rt_core::bvh::{Bvh2, Node2};
use rt_core::math::*;
use std::cmp::Reverse;

const NONE: u32 = u32::MAX;

struct Tree {
    b: Vec<Aabb>,
    /// children; a leaf has NONE and its range of primitives in `data`
    kid: Vec<[u32; 2]>,
    up: Vec<u32>,
    data: Vec<(u32, u32)>,
    root: u32,
}
impl Tree {
    fn swap_child(&mut self, parent: u32, old: u32, new: u32) {
        if parent == NONE {
            self.root = new;
        } else {
            let k = &mut self.kid[parent as usize];
            k[(k[1] == old) as usize] = new;
        }
        self.up[new as usize] = parent;
    }
    fn refit(&mut self, mut i: u32) {
        while i != NONE {
            let [l, r] = self.kid[i as usize];
            let b = self.b[l as usize].union(self.b[r as usize]);
            if b == self.b[i as usize] {
                return;
            }
            self.b[i as usize] = b;
            i = self.up[i as usize];
        }
    }
    /// Take `n` out. Its parent becomes unused and is returned.
    fn cut(&mut self, n: u32) -> u32 {
        let p = self.up[n as usize];
        let [l, r] = self.kid[p as usize];
        let g = self.up[p as usize];
        self.swap_child(g, p, if l == n { r } else { l });
        self.refit(g);
        p
    }
    /// Put `n` next to `at`, with the unused node `p` as their parent
    fn paste(&mut self, n: u32, p: u32, at: u32) {
        let g = self.up[at as usize];
        self.swap_child(g, at, p);
        self.kid[p as usize] = [at, n];
        (self.up[at as usize], self.up[n as usize]) = (p, p);
        self.b[p as usize] = self.b[at as usize].union(self.b[n as usize]);
        self.refit(g);
    }
    /// The node next to which `n` costs least; `todo` is scratch memory
    fn search(&self, n: u32, todo: &mut Vec<(f64, u32)>) -> u32 {
        let b = self.b[n as usize];
        let own = b.area() as f64;
        let mut best = (f64::INFINITY, self.root);
        todo.clear();
        todo.push((0.0, self.root));
        while let Some((above, i)) = todo.pop() {
            // `above`: growth of all ancestors; no place below can do better than that plus the box itself
            if above + own >= best.0 {
                continue;
            }
            let grown = b.union(self.b[i as usize]).area() as f64;
            if above + grown < best.0 {
                best = (above + grown, i);
            }
            let [l, r] = self.kid[i as usize];
            let above = above + grown - self.b[i as usize].area() as f64;
            if l != NONE && above + own < best.0 {
                let d = |k: u32| b.union(self.b[k as usize]).area() - self.b[k as usize].area();
                let (l, r) = if d(l) < d(r) { (r, l) } else { (l, r) };
                todo.extend([(above, l), (above, r)]);
            }
        }
        best.1
    }
}

pub fn reinsert(t: &mut Bvh2, passes: u32) {
    let n = t.nodes.len();
    if n < 7 || passes == 0 {
        return;
    }
    let mut w = Tree { b: t.nodes.iter().map(|n| n.aabb()).collect(), kid: vec![[NONE; 2]; n], up: vec![NONE; n], data: t.nodes.iter().map(|n| (n.first, n.count)).collect(), root: 0 };
    for (i, k) in t.nodes.iter().enumerate().filter(|(_, k)| !k.is_leaf()) {
        w.kid[i] = [k.first, k.first + 1];
        (w.up[k.first as usize], w.up[k.first as usize + 1]) = (i as u32, i as u32);
    }
    let mut todo = vec![];
    let mut order: Vec<(u32, u32)> = vec![];
    for _ in 0..passes {
        order.clear();
        order.extend((0..n as u32).map(|i| (w.b[i as usize].area().to_bits(), i)));
        order.sort_unstable_by_key(|&(a, i)| (Reverse(a), i));
        for &(_, i) in &order[..n * 2 / 3] {
            let p = w.up[i as usize];
            if p == NONE || w.up[p as usize] == NONE {
                continue; // the root and its children stay
            }
            let free = w.cut(i);
            let at = w.search(i, &mut todo);
            w.paste(i, free, at);
        }
    }
    // back to the order of rt-core: siblings side by side, behind their parent
    let node = |i: u32| { let (b, d) = (w.b[i as usize], w.data[i as usize]); Node2 { lo: b.lo.into(), hi: b.hi.into(), first: d.0, count: if w.kid[i as usize][0] == NONE { d.1 } else { 0 } } };
    let mut out = Vec::with_capacity(n);
    out.push(node(w.root));
    let mut open = vec![(w.root, 0usize)];
    while let Some((i, at)) = open.pop() {
        let [l, r] = w.kid[i as usize];
        if l != NONE {
            let k = out.len();
            out[at].first = k as u32;
            out.extend([node(l), node(r)]);
            open.extend([(r, k + 1), (l, k)]);
        }
    }
    t.nodes = out;
}

#[cfg(test)]
mod tests {
    use super::*;
    use rt_core::bvh::{BuildCfg, PrimRef};
    use rt_core::testscene::Rng;
    #[test]
    fn keeps_every_primitive_and_lowers_the_cost() {
        let mut r = Rng::new(2);
        for n in [1usize, 2, 5, 40, 3000] {
            let mut refs: Vec<PrimRef> = (0..n).map(|i| { let p = r.v3() * 1000.0; PrimRef::new(Aabb::new(p, p + r.v3() * r.range(1.0, 200.0)), i as u32) }).collect();
            let cfg = BuildCfg { leaf_max: 1, lanes: 1, node_cost: 1.0 };
            let mut t = Bvh2::build(&mut refs, cfg);
            let before = t.sah_cost(&cfg);
            reinsert(&mut t, 2);
            let after = t.sah_cost(&cfg);
            assert!(after <= before * 1.0001, "{n}: {before} -> {after}");
            println!("{n}: {before} -> {after}");
            let mut seen = vec![0; n];
            for (i, k) in t.nodes.iter().enumerate() {
                if k.is_leaf() {
                    (k.first..k.first + k.count).for_each(|p| seen[t.prims[p as usize] as usize] += 1);
                } else {
                    let u = t.nodes[k.first as usize].aabb().union(t.nodes[k.first as usize + 1].aabb());
                    assert!(k.first as usize > i && u == k.aabb());
                }
            }
            assert!(seen.iter().all(|&c| c == 1));
        }
    }
}
