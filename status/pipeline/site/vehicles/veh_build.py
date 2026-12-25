"""Builds the vehicles: python3 veh_build.py [id ...] [--lods 012] [--out dir] [--table] [--far]    -> assets/vehicles/<id>.glb, assets/vehicles/far.glb, data/vehicles.json

assets/vehicles/<id>.glb holds the nodes LOD0, LOD1, LOD2 (the drawing code has room for three levels). The fourth level, at most 60 triangles for traffic beyond about 150 m, is in
ONE extra file, assets/vehicles/far.glb, with one node per vehicle id.
Below every LOD node: body, wheel_<place> (axle as origin, may turn) and tyre_<place> (same origin, stays, because it is flattened where it stands on the road)."""
import argparse, json, time, traceback
from veh_kit import *
import veh_cars, veh_far, veh_heavy, veh_two
from veh_car import Car


def make(vid, lod):
    k = Kit(lod)
    if vid in veh_cars.SPECS: Car(veh_cars.SPECS[vid]).build(k)
    elif vid in veh_heavy.HEAVY: veh_heavy.HEAVY[vid](k)
    elif vid in veh_two.TWO: veh_two.TWO[vid](k)
    else: raise SystemExit("unknown vehicle " + vid)
    return k


def build(vid, lods=(0, 1, 2), out=None):
    g = Glb(); info = {}; k0 = None; halves = {n: Glb() for n in ("front", "rear")} if vid == "metronit" else {}
    for l in lods:
        t = time.time(); k = make(vid, l); k0 = k0 or k; root = g.node(f"LOD{l}"); P = np.concatenate([q["P"] for n in k.nodes.values() for L in n.b.values() for q in L]); lo, hi = P.min(0), P.max(0); foot = (hi[0] - .05, lo[1] + .05, hi[1] - .05); by, ids = {}, {}
        for n, m, q in bake(k, foot, rays=(36, 24, 16)[l]): by.setdefault(n, []).append((m, weld(q)))
        for n in sorted(by, key=lambda n: ":" in n): p, _, short = n.rpartition(":"); ids[n] = g.node(short, ids[p] if p else root, k.nodes[n].at, by[n], k.nodes[n].extras, k.nodes[p].at if p else (0, 0, 0))
        for h, gh in halves.items():                                # the halves of the bus once more as files of their own, origin of the rear one = the joint
            r, o = gh.node(f"LOD{l}"), k.nodes[h].at; gh.node("body", r, o, by[h], base=o); [gh.node(n.split(":")[1], r, k.nodes[n].at, by[n], base=o) for n in by if n.startswith(h + ":")]
        info[l] = dict(tris=int(sum(len(q["I"]) for p in by.values() for _, q in p)), lo=lo.round(3).tolist(), hi=hi.round(3).tolist()); c = {}
        for p in by.values():
            for m, q in p: c[m] = c.get(m, 0) + len(q["I"])
        print(vid, "LOD", l, info[l]["tris"], "triangles", f"{k.gaps} open edges" if k.gaps else "closed", info[l]["lo"], info[l]["hi"], "%.1f s" % (time.time() - t), dict(sorted(c.items(), key=lambda t: -t[1])[:8]), flush=True)
    f = Path(out or ROOT / "assets/vehicles") / f"{vid}.glb"; print(f, g.save(f) // 1024, "KB", flush=True); [gh.save(f.with_name(f"{vid}_{h}.glb")) for h, gh in halves.items()]; return info, k0


INFO = dict(  # id: English, Hebrew, share of the paints 0-7 (white, black, graphite, silver, blue, red, beige, dark green); none = fixed colours
    sedan=("Executive saloon", "מכונית מנהלים", (30, 22, 18, 18, 8, 2, 2, 0)), sedan_b=("Compact saloon", "מכונית משפחתית", (48, 8, 14, 18, 6, 3, 3, 0)), hatchback=("Small hatchback", "מכונית קטנה", (46, 7, 12, 17, 8, 7, 3, 0)), suv=("SUV", "רכב פנאי", (44, 13, 16, 15, 7, 3, 1, 1)), suv_b=("Small crossover", "קרוסאובר קטן", (46, 9, 14, 15, 8, 6, 2, 0)),
    van=("Panel van", "רכב מסחרי סגור", (86, 0, 3, 8, 2, 1, 0, 0)), pickup=("Pickup, double cab", "טנדר", (62, 5, 9, 17, 3, 2, 2, 0)), taxi=("Taxi", "מונית", ()), minibus=("Minibus", "מיניבוס", (88, 0, 2, 10, 0, 0, 0, 0)), truck_box=("Box lorry", "משאית ארגז", (90, 0, 0, 0, 7, 3, 0, 0)), truck_tipper=("Three-axle tipper", "משאית רכינה", (55, 0, 0, 0, 20, 17, 8, 0)),
    truck_crane=("Flatbed lorry with loading crane", "משאית מנוף", (72, 0, 0, 0, 14, 14, 0, 0)), scooter=("Scooter with top box", "קטנוע", (30, 22, 14, 10, 8, 16, 0, 0)), kick_scooter=("Electric kick scooter", "קורקינט חשמלי", ()), bicycle=("Bicycle", "אופניים", (12, 26, 14, 14, 14, 14, 0, 6)), metronit=("Articulated city bus", "אוטובוס מפרקי (מטרונית)", ()))


def lights(k):
    """middle of every lamp of the fine model: [x, y, z] per side"""
    out = {}
    for key, ms in (("head", ("headlight",)), ("tail", ("taillight", "veh_tail_guide"))):
        L = []
        for n, node in k.nodes.items():
            for q in [q for m in ms for q in node.b.get(m, [])]: P = q["P"][q["I"]].reshape(-1, 3, 3); a = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1); L.append((P.mean(1), a))
        if not L: out[key] = []; continue
        C, A = np.concatenate([l[0] for l in L]), np.concatenate([l[1] for l in L]); wide = np.abs(C[:, 0]).max() > .12; out[key] = [np.average(C[s], axis=0, weights=A[s]).round(3).tolist() for s in ((C[:, 0] < 0, C[:, 0] >= 0) if wide else (C[:, 0] < 9,)) if s.any()]
    return out


def strips(k):
    """indicators in front (light strip) and behind (amber lens, else the lower bar of the tail light) and brake lights (upper bar): the longest straight piece of the lamp, left and right: [x, y, z, half height, width / height, yaw],
    y = foremost point of the cover over it, yaw = radians by which it looks outwards, both from the cover, so that the bar follows its bend. src/world/site_traffic.js lays a flat bar 5 mm in front of it"""
    def of(m): L = [q["P"][q["I"]].reshape(-1, 3, 3) for n in k.nodes.values() for q in n.b.get(m, [])]; return np.concatenate(L) if L else np.zeros((0, 3, 3))
    def grid(n): u, v = np.meshgrid(*[np.linspace(0, 1, n)] * 2); s = u + v <= 1 + 1e-9; return np.stack([1 - u[s] - v[s], u[s], v[s]], 1)
    axle = [n.at[1] for name, n in k.nodes.items() if "wheel_" in name]; out = {}; D = .006
    def cover(T, x, z, end):
        """the outermost face of the triangles T at the places (x, z) of the picture seen from the front or from behind"""
        a, b, c = T[None, :, 0], T[None, :, 1], T[None, :, 2]; X, Z = x[:, None], z[:, None]; f = lambda p, q, r, s: p * s - q * r; bx, bz, cx, cz = b[..., 0] - a[..., 0], b[..., 2] - a[..., 2], c[..., 0] - a[..., 0], c[..., 2] - a[..., 2]; px, pz = X - a[..., 0], Z - a[..., 2]; d = f(bx, bz, cx, cz); d = np.where(np.abs(d) < 1e-12, np.nan, d); U, V = f(px, pz, cx, cz) / d, f(bx, bz, px, pz) / d
        y = np.where((U >= -1e-6) & (V >= -1e-6) & (U + V <= 1 + 1e-6), (a[..., 1] + U * (b[..., 1] - a[..., 1]) + V * (c[..., 1] - a[..., 1])) * end, -np.inf); return y.max(1) if T.size else np.full(len(x), -np.inf)
    K = np.concatenate([of(m) for m in ("veh_lens", "veh_lens_red", "veh_amber", "veh_white_lens")])        # clear ones lie over the amber and the white lens, too
    for key, end, names, wide, pick in (("turn", 1, ("veh_drl", "headlight"), .15, 0), ("turn_rear", -1, ("veh_amber", "veh_tail_guide", "taillight"), .15, 0), ("brake", -1, ("veh_tail_guide", "taillight"), .26, -1)):
        for m in names:
            T = of(m); W = grid(41 if len(T) < 6000 else 9); n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-15)[:, None]; ok = (n[:, 1] * end > .35) & (T[:, :, 1].mean(1) * end > max(y * end for y in axle) + .15); r = []
            for sg in (-1, 1):
                P = np.einsum("pc,tcd->tpd", W, T[ok & (T[:, :, 0].mean(1) * sg > .05)]).reshape(-1, 3); X, Y, Z = P[:, 0] * sg, P[:, 1] * end, P[:, 2]; C = []
                for i in np.unique(np.floor(X / D)).astype(int):                    # columns 6 mm wide: height and front of the bar in each
                    q = np.floor(X / D) == i; z = np.sort(Z[q]); c = np.split(z, np.nonzero(np.diff(z) > .014)[0] + 1)[pick]; C.append((i, c[0], c[-1], Y[q & (Z >= c[0]) & (Z <= c[-1])].max()))
                if not C: break
                C = np.array(C); th = C[:, 2] - C[:, 1]; C = C[th <= 1.8 * np.median(th) + .004]; best = (0,); yc = cover(K, (C[:, 0] + .5) * D * sg, (C[:, 1] + C[:, 2]) / 2, end); there = np.abs(yc - C[:, 3]) < .06
                if there.mean() > .6: C = C[there]; C[:, 3] = yc[there]
                hz, thick = (C[:, 1] + C[:, 2]) / 2, max(float(np.median(C[:, 2] - C[:, 1])), .008)
                for i in range(len(C)):
                    for j in range(i, len(C)):
                        dx, dy = (C[j, 0] - C[i, 0] + 1) * D, C[i, 3] - C[j, 3]; w = np.hypot(dx, dy); f = np.arctan2(dy, dx) if j > i else 0
                        if w > wide or C[j, 0] - C[i, 0] > j - i + 3 or np.ptp(hz[i:j + 1]) > thick: break        # the bar lies level: it ends where the light guide bends up or down
                        if abs(f) < .9 and np.abs(C[i:j + 1, 3] - np.interp(C[i:j + 1, 0], C[[i, j], 0], C[[i, j], 3]) if j > i else 0).max() < .005: best = max(best, (round(w + .1 * C[i, 0] * D, 4), i, j, w, f))
                if len(best) < 2: break
                _, i, j, w, f = best; q = C[i:j + 1]; mid = (q[:, 1] + q[:, 2]) / 2; b_ = np.polyfit(q[:, 0] * D, mid, 1)[0] if j > i + 2 else 0; h = max((np.median(q[:, 2] - q[:, 1]) + .4 * abs(b_) * w) / 2, .006); h = min(h, .065); x = (q[0, 0] + q[-1, 0] + 1) / 2 * D
                px = (q[:, 0] + .5) * D; yc = cover(K, px * sg, np.full(len(px), mid.mean()), end); ok2 = np.isfinite(yc); up = 0
                if there.mean() > .6: e2 = [cover(K, px * sg, np.full(len(px), mid.mean() + d), end) for d in (-h, h)]; up = max(.002, *(float((e - yc)[np.isfinite(e) & ok2].max(initial=0)) for e in e2)); up = min(up, .012)          # a leaning cover: the lower edge of the bar must not dip into it
                if there.mean() > .6 and ok2.all() and j > i: f = np.arctan2(yc[0] - yc[-1], px[-1] - px[0]); q[:, 3] = yc
                y = (q[:, 3] + np.tan(f) * (px - x)).max() + up; r.append([round(float(o), 3) for o in (sg * x, end * y, mid.mean(), h, max(w / 2 / h, .4), sg * f)])
            if len(r) == 2: out[key] = r; break
    for t, b in zip(out.get("turn_rear", ()), out.get("brake", ())):                 # one bar for both: the indicator gets its lower third
        w, u = t[3] * t[4], b[3] * b[4]
        if abs(t[0] - b[0]) < w + u and abs(t[2] - b[2]) < t[3] + b[3] - .004: lo, hi = b[2] - b[3], b[2] + b[3]; h = (hi - lo) * .17; t[:] = [*b[:2], round(lo + h, 3), round(h, 3), round(u / h, 3), b[5]]; h = (hi - lo) * .30; b[2:5] = [round(hi - h, 3), round(h, 3), round(u / h, 3)]
    return out


def table(vid, info, k0):
    en, he, mix = INFO[vid]; lo, hi = info[2]["lo"], info[2]["hi"]; ax = sorted({round(float(n.at[1]), 3) for name, n in k0.nodes.items() if "wheel_" in name}, reverse=True); wr = max(float(n.at[2]) for name, n in k0.nodes.items() if "wheel_" in name); kf = veh_far.far(Kit(2), vid); W = BODY.get(vid) or round(2 * max(x for _, x in veh_cars.SPECS[vid]["plan"]), 3)      # width of the body, without mirrors
    e = dict(name_en=en, name_he=he, size=[W, round(hi[1] - lo[1], 3), round(hi[2], 3)], bbox=[lo, hi], lods=[info[l]["tris"] for l in (0, 1, 2)] + [kf.ntris()], glb=f"assets/vehicles/{vid}.glb", far=dict(glb="assets/vehicles/far.glb", node=vid), paints=[i for i, v in enumerate(mix) if v], paint_mix=list(mix), axles=ax, wheelbase=round(ax[0] - (ax[1] if len(ax) == 2 or vid == "metronit" else (ax[1] + ax[2]) / 2), 3), wheel_r=round(wr, 3), lights={**lights(k0), **strips(k0)})
    if vid == "metronit": e.update(joint=[0, veh_heavy.YJ, 0], parts=[dict(glb="assets/vehicles/metronit_front.glb", at=[0, 0, 0]), dict(glb="assets/vehicles/metronit_rear.glb", at=[0, veh_heavy.YJ, 0])])
    return e
BODY = dict(pickup=1.86, metronit=2.55, truck_box=2.28, truck_tipper=2.5, truck_crane=2.5, scooter=.70, kick_scooter=.48, bicycle=.62)


def save_table(new, out=None):
    import fcntl; lock = open(Path(tempfile.gettempdir()) / "vehicles_table.lock", "w"); fcntl.flock(lock, fcntl.LOCK_EX)              # several builds may run side by side
    f = Path(out) / "vehicles.json" if out else ROOT / "data/vehicles.json"; old = json.loads(f.read_text()) if f.exists() else {}; old.update(new); f.write_text("{\n" + ",\n".join(f" {json.dumps(i)}: {json.dumps(old[i], ensure_ascii=False, separators=(', ', ': '))}" for i in INFO if i in old) + "\n}\n"); print(f, len(old), "vehicles")


def build_far(out=None):
    g = Glb()
    for vid in INFO:
        k = veh_far.far(Kit(2), vid); g.node(vid, prims=[(m, weld(q)) for m, q in k.merged("body").items()]); n = k.ntris(); print("far", vid, n, "" if n <= 60 else "TOO MANY")
    f = Path(out or ROOT / "assets/vehicles") / "far.glb"; print(f, g.save(f) // 1024, "KB")


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("ids", nargs="*"); a.add_argument("--lods", default="012"); a.add_argument("--out"); a.add_argument("--far", action="store_true"); a = a.parse_args(); T = {}; L = [int(c) for c in a.lods]
    for i in a.ids or ([] if a.far else INFO):
        try:
            info, k0 = build(i, L, a.out)
            if L == [0, 1, 2]: save_table({i: table(i, info, k0)}, a.out)
        except Exception: print(i, "FAILED"); traceback.print_exc(limit=-4)
    if a.far or not a.ids: build_far(a.out)
