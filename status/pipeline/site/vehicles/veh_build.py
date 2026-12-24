"""Builds the vehicles: python3 veh_build.py [id …] [--lods 012] [--out dir] [--no-table]    -> assets/vehicles/<id>.glb, data/vehicles.json"""
import argparse, json, time
from veh_kit import *
import veh_cars


def make(vid, lod):
    k = Kit(lod)
    if vid in veh_cars.SPECS: c = veh_cars.Car(veh_cars.SPECS[vid]); c.build(k)
    else: raise SystemExit("unknown vehicle " + vid)
    return k


def build(vid, lods=(0, 1, 2), out=None):
    g = Glb(); info = {}
    for l in lods:
        t = time.time(); k = make(vid, l); root = g.node(f"LOD{l}"); P = np.concatenate([q["P"] for n in k.nodes.values() for L in n.b.values() for q in L]); lo, hi = P.min(0), P.max(0); foot = (hi[0] - .05, lo[1] + .05, hi[1] - .05); by = {}
        for n, m, q in bake(k, foot, rays=(36, 24, 16)[l]): by.setdefault(n, []).append((m, weld(q)))
        for n, prims in by.items(): g.node(n, root, k.nodes[n].at, prims, k.nodes[n].extras)
        info[l] = dict(tris=int(sum(len(q["I"]) for p in by.values() for _, q in p)), lo=lo.round(3).tolist(), hi=hi.round(3).tolist()); print(vid, "LOD", l, info[l]["tris"], "triangles", info[l]["lo"], info[l]["hi"], "%.1f s" % (time.time() - t), {n: sum(len(q["I"]) for _, q in p) for n, p in by.items()} if l == 0 else "", flush=True)
    f = Path(out or ROOT / "assets/vehicles") / f"{vid}.glb"; print(f, g.save(f) // 1024, "KB"); return info


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("ids", nargs="*"); a.add_argument("--lods", default="012"); a.add_argument("--out"); a = a.parse_args()
    for i in a.ids or veh_cars.SPECS: build(i, [int(c) for c in a.lods], a.out)
