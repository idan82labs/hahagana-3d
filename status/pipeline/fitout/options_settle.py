#!/usr/bin/env python3
"""options_settle - what stands on a table touches it, what hangs on a wall touches the wall.

    python3 options_settle.py [L04 ...]                    only a report, nothing is written

The layouts place things by the box of a model.  A meeting table is .746 high with the lid of its power unit, its wood ends at .740, so a laptop at .746
hangs 6 mm in the air; a panel placed on the line of a partition hangs in front of the plaster by its thickness.  settle() measures both on the finished
models and is the last step of options_merge.merge(), so every floor file has it, whoever wrote the layouts:

  stands    an object with a height z: rays go down from its contact points to the models below it, z becomes the height of the surface (lower quarter: a lid of 4 mm
            may end inside a foot, air under the foot would be seen)
  hangs     an object with mount "wall": 25 rays go from its back to the walls of the storey (bld_Lxx, fitout_Lxx); it moves back by the smallest gap

Only gaps up to 30 mm are closed, anything larger is reported and left alone.  Objects of the drawn layout "plan" keep their drawn place in "from": [x, y, z],
the next merge starts from there again."""
import json, math, struct, sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "shell"), str(HERE.parent / "plan")]
from plans import OWN, ROOT, floors  # noqa: E402
from plain import plain, slicer  # noqa: E402
import L05_check as X  # noqa: E402  (triangles() of the furniture models)

CAT, FAR = slicer(X).CAT, .030
WALLS = ("acoustic_slats", "acoustic_panel", "basin_acc", "gallery_painting", "gallery_painting_b", "gallery_painting_c", "grab_bar", "grab_bars", "hand_dryer", "kitchen_splash", "kitchen_wall_units", "kitchen_wall_units_s",
         "mirror_wall", "shower_seat", "shower_set", "changing_table", "towel_dispenser", "tv_wall", "whiteboard", "menu_board", "menu_board_wide", "thermostat", "wall_socket", "wall_switch", "fire_cabinet")
_tri, _foot, _wall = {}, {}, {}


def model(id, wd=None):
    """(n,3,3) triangles of the finest level, stretched like the renderer does"""
    c = CAT[id]
    (x0, y0, _), (x1, y1, _) = c.get("bbox") or ((-c["size"][0] / 2, -c["size"][1] / 2, 0), (c["size"][0] / 2, c["size"][1] / 2, 0))
    hx, hy = max(-x0, x1), max(-y0, y1)
    b = c.get("border") or min(.14, .3 * min(hx, hy))
    dx = dy = 0
    if wd and c.get("stretch"):
        dx = round((wd[0] - 2 * hx) / 2, 4)
        dy = round((wd[1] - 2 * hy) / 2, 4) if c["stretch"] == "wd" and len(wd) > 1 else 0
    if (id, dx, dy) not in _tri:
        t = X.triangles(id).copy()
        for a, h, d in ((0, hx, dx), (1, hy, dy)):
            if d:
                v, i = np.abs(t[..., a]), max(h - b, .3 * h)
                t[..., a] = np.sign(t[..., a]) * np.where(v > i, v + d, v * (i + d) / i)
        _tri[id, dx, dy] = t
    return _tri[id, dx, dy]


def foot(id, wd=None):
    """up to 13 points (x, y) on which the object stands, a little inside its outline, and the height of its lowest point"""
    k = (id, *(wd or ()))
    if k not in _foot:
        v = model(id, wd).reshape(-1, 3)
        z = v[:, 2].min()
        h = cv2.convexHull(v[v[:, 2] < z + .003][:, :2].astype(np.float32))[:, 0]
        c = (h.min(0) + h.max(0)) / 2
        h = h[np.unique(np.linspace(0, len(h) - 1, 12).astype(int))]
        _foot[k] = np.vstack([c, c + (h - c) * .8]), z
    return _foot[k]


def turn(q):
    a = math.radians(q.get("rot", 0) or 0)
    return math.cos(a), math.sin(a)


def tops(q, P, high):
    """height of the highest surface of object q under each point P, below `high`; nan where there is none"""
    c, s = turn(q)
    k, z0 = q.get("s", 1) or 1, q.get("z", 0) or 0
    d = (P - q["p"]) / k
    p = np.stack([d[:, 0] * c + d[:, 1] * s, -d[:, 0] * s + d[:, 1] * c], 1)
    t = model(q["id"], q.get("wd"))
    lo, hi = t[..., :2].min(1), t[..., :2].max(1)
    out = np.full(len(P), np.nan)
    for i, (x, y) in enumerate(p):
        w = t[(lo[:, 0] <= x) & (hi[:, 0] >= x) & (lo[:, 1] <= y) & (hi[:, 1] >= y)]
        if not len(w):
            continue
        a, b, e = w[:, 0], w[:, 1] - w[:, 0], w[:, 2] - w[:, 0]
        det = b[:, 0] * e[:, 1] - b[:, 1] * e[:, 0]
        ok = np.abs(det) > 1e-10
        det = np.where(ok, det, 1)
        u = ((x - a[:, 0]) * e[:, 1] - (y - a[:, 1]) * e[:, 0]) / det
        v = (b[:, 0] * (y - a[:, 1]) - b[:, 1] * (x - a[:, 0])) / det
        z = (a[:, 2] + u * b[:, 2] + v * e[:, 2]) * k + z0
        ok &= (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (z < high)
        if ok.any():
            out[i] = z[ok].max()
    return out


def stands(q, I):
    """how far the object hangs above what is below it (m, + = air), or None"""
    F, low = foot(q["id"], q.get("wd"))
    c, s = turn(q)
    k = q.get("s", 1) or 1
    P = np.stack([F[:, 0] * c - F[:, 1] * s, F[:, 0] * s + F[:, 1] * c], 1) * k + q["p"]
    base = q["z"] + low * k
    H = np.full(len(P), np.nan)
    for o in I:
        if o is q or o["id"] not in CAT or CAT[o["id"]].get("mount") == "ceiling" or (o.get("z", 0) or 0) > q["z"] - .05:
            continue
        w = o.get("wd") or CAT[o["id"]]["size"]
        if math.dist(o["p"], q["p"]) > math.hypot(w[0], w[1] if len(w) > 1 and w[1] else CAT[o["id"]]["size"][1]) / 2 * (o.get("s", 1) or 1) + .3:
            continue
        H = np.fmax(H, tops(o, P, base + .012))
    ok = np.isfinite(H)
    return base - float(np.percentile(H[ok], 25)) if ok.mean() >= .5 else None


def shell(level):
    """upright triangles of a storey: (triangles, lower corners, upper corners, office, layout), office "" = the building itself"""
    if level not in _wall:
        T, O, K = [], [], []
        for f in (f"bld_{level}", f"fitout_{level}"):
            p = ROOT / f"assets/geo/{f}.glb"
            if not p.exists():
                continue
            b = plain(p).read_bytes()
            n = struct.unpack("<I", b[12:16])[0]
            j, B = json.loads(b[20:20 + n]), b[28 + n:]

            def acc(i):
                a = j["accessors"][i]
                v = j["bufferViews"][a["bufferView"]]
                t, c, o = X._T[a["componentType"]], X._N[a["type"]], v.get("byteOffset", 0) + a.get("byteOffset", 0)
                return np.ndarray((a["count"], c), t, B, o, (v.get("byteStride") or c * np.dtype(t).itemsize, np.dtype(t).itemsize))
            for x in j["nodes"]:
                name = x.get("name", "")
                if "mesh" not in x or "proxy" in name or "LOD1" in name or "LOD2" in name or name.endswith("/lights"):
                    continue
                a = name.split("/")
                for q in j["meshes"][x["mesh"]]["primitives"]:
                    t = acc(q["attributes"]["POSITION"]).astype(float)[acc(q["indices"]).ravel().astype(int)].reshape(-1, 3, 3) + x.get("translation", (0, 0, 0))
                    t = np.stack([t[..., 0], -t[..., 2], t[..., 1]], -1)
                    m = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
                    t = t[np.abs(m[:, 2]) < .2 * np.maximum(np.linalg.norm(m, axis=1), 1e-12)]
                    T.append(t)
                    O += [a[0] if f.startswith("fit") else ""] * len(t)
                    K += [a[1] if f.startswith("fit") else ""] * len(t)
        T = np.concatenate(T or [np.zeros((0, 3, 3))])                 # nothing: the storey has not been built yet
        _wall[level] = T, T.min(1), T.max(1), np.array(O), np.array(K)
    return _wall[level]


def hangs(q, level, office, kind):
    """air behind an object on a wall (m), or None when there is no wall behind most of it"""
    T, lo, hi, O, K = shell(level)
    f = CAT[q["id"]]
    (x0, y0, z0), (x1, _, z1) = f["bbox"]
    k, (c, s) = q.get("s", 1) or 1, turn(q)
    w = q["wd"][0] if q.get("wd") else (x1 - x0) * k
    y0 *= k
    G = np.array([(x * w, z) for x in (-.47, -.24, 0, .24, .47) for z in np.linspace((z0 + .015) * k, (z1 - .015) * k, 5)])
    P = np.stack([G[:, 0] * c - (y0 + .12) * s + q["p"][0], G[:, 0] * s + (y0 + .12) * c + q["p"][1], G[:, 1] + (q.get("z", 0) or 0)], 1)
    d = np.array([s, -c, 0.])
    a, b = np.minimum(P, P + d * .2).min(0) - .01, np.maximum(P, P + d * .2).max(0) + .01
    t = T[((lo <= b) & (hi >= a)).all(1) & ((O == "") | ((O == office) & (K == kind)))]
    if not len(t):
        return None
    e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    h = np.cross(d, e2)
    det = (e1 * h).sum(1)
    ok = np.abs(det) > 1e-12
    det = np.where(ok, det, 1)
    r = P[:, None] - t[None, :, 0]
    u = (r * h).sum(2) / det
    g = np.cross(r, e1[None])
    v = (g @ d) / det
    D = (g * e2).sum(2) / det
    D = np.where(ok & (u >= -1e-4) & (v >= -1e-4) & (u + v <= 1.0001) & (D > 0) & (D < .5), D, np.inf).min(1)
    ok = np.isfinite(D)
    return float(D[ok].min()) - .12 if ok.mean() >= .6 else None


def settle(level, D, fresh=(), say=None):
    """moves the objects of one floor in place -> {"stands": n, "hangs": n}; `fresh` = layouts that come from their sources at every merge"""
    n = {"stands": 0, "hangs": 0}
    for office, v in D.items():
        if not isinstance(v, dict) or office == "common":
            continue
        for kind, L in v.items():
            if not isinstance(L, dict) or "items" not in L:
                continue
            drawn, extra = L["items"], L.get("extras") or []
            for q in drawn + extra:
                if "from" in q:                                  # back to the drawn place
                    q["p"] = q["from"][:2]
                    if len(q["from"]) > 2:
                        q["z"] = q["from"][2]
                    del q["from"]
            I = [q for q in drawn + extra if q["id"] in CAT]
            keep = {id(q) for q in drawn} if kind not in fresh else set()
            for q in I:
                f = CAT[q["id"]]
                start = [*q["p"], *([q["z"]] if q.get("z") else [])]
                if q["id"] in WALLS and f.get("bbox"):
                    e = hangs(q, level, office, kind)
                    if e is not None and .0008 < e <= FAR:
                        c, s = turn(q)
                        q["p"] = [round(q["p"][0] + s * e, 4), round(q["p"][1] - c * e, 4)]
                        n["hangs"] += 1
                    elif say and e is not None and e > FAR:
                        say(level, office, kind, q["id"], q["p"], f"{e * 1000:.0f} mm in front of the wall")
                elif q.get("z") and f.get("mount") not in ("wall", "ceiling"):
                    e = stands(q, I)
                    if e is not None and .0008 < abs(e) <= FAR:
                        q["z"] = round(q["z"] - e, 4)
                        n["stands"] += 1
                    elif say and (e is None or abs(e) > FAR):
                        say(level, office, kind, q["id"], q["p"], q["z"], "nothing below" if e is None else f"{e * 1000:.0f} mm above what is below")
                if id(q) in keep and start != [*q["p"], *([q["z"]] if q.get("z") else [])]:
                    q["from"] = start
    return n


if __name__ == "__main__":
    for lv in sys.argv[1:] or floors():
        print(lv, settle(lv, json.loads((ROOT / f"data/layouts/{lv}.json").read_text(encoding="utf-8")), say=lambda *a: print("  ", *a)), flush=True)
