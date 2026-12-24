#!/usr/bin/env python3
"""L06_check - checks floors 6-10 beyond plantools.audit.

    python3 L06_check.py           areas, collisions of the real models, door leaves, seats, monitors, zones
    python3 L06_check.py raster    and the distance between the JSON and the raster of page 22 (needs the brochure pages of plantools)

Collisions are tested with the silhouettes of the models in ten height bands (read from the GLB files, stretched like the renderer does), so
a chair may stand under a table but not in its leg, and nothing may touch a wall, a column or a door leaf."""
import functools, json, math, struct, sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
import shapely
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plantools as pt  # noqa: E402
import L06 as B  # noqa: E402
import L06_data as D  # noqa: E402

SEAT = {"chair_task", "chair_visitor", "chair_meeting", "armchair_lounge", "bar_stool"}
TABLE = {"desk_bench", "desk_exec", "desk_return", "table_meeting", "table_round_150", "reception_desk", "table_high"}
BANDS = [(0, .06), (.06, .2), (.2, .35), (.35, .5), (.5, .62), (.62, .70), (.70, .80), (.80, .95), (.95, 1.2), (1.2, 2.4)]


def load():
    return pt.load_level("L06"), {k: v["plan"] for k, v in json.loads((pt.DATA / "layouts/L06.json").read_text()).items() if "plan" in v}


# ------------------------------------------------------------------------------------------------------------- silhouettes of the models
def mesh(id):
    """vertices (x, y, z up) and triangles of LOD 0"""
    b = (B.DATA.parent / B.CAT[id]["glb"]).read_bytes()
    n = struct.unpack("<I", b[12:16])[0]
    j, blob = json.loads(b[20:20 + n]), b[28 + n:]
    T = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}

    def read(i):
        a = j["accessors"][i]
        v, c = j["bufferViews"][a["bufferView"]], {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        t = np.dtype(T[a["componentType"]])
        return np.ndarray((a["count"], c), t, blob, v.get("byteOffset", 0) + a.get("byteOffset", 0), (v.get("byteStride") or t.itemsize * c, t.itemsize)).astype(float)
    V, F, o = [], [], 0
    for p in j["meshes"][j["nodes"][0]["mesh"]]["primitives"]:
        v = read(p["attributes"]["POSITION"])
        V.append(v)
        F.append(read(p["indices"]).astype(int).reshape(-1, 3) + o)
        o += len(v)
    V = np.vstack(V)
    return np.c_[V[:, 0], -V[:, 2], V[:, 1]], np.vstack(F)


def cut(P, z0, z1):
    """the part of a triangle between two heights"""
    for z, s in ((z0, 1), (z1, -1)):
        Q = []
        for a, b in zip(P, P[1:] + P[:1]):
            da, db = (a[2] - z) * s, (b[2] - z) * s
            if da >= 0:
                Q.append(a)
            if (da >= 0) != (db >= 0):
                Q.append(tuple(np.array(a) + (np.array(b) - a) * da / (da - db)))
        P = Q
    return P


@functools.lru_cache(None)
def bands(id, res=.004):
    """outline of the model per height band, 4 mm raster"""
    V, F = mesh(id)
    lo, hi = V.min(0) - .03, V.max(0) + .03
    T, out = V[F], []
    for z0, z1 in BANDS:
        m = np.zeros((int((hi[1] - lo[1]) / res) + 1, int((hi[0] - lo[0]) / res) + 1), np.uint8)
        for t in T[(T[:, :, 2].max(1) > z0 + 1e-6) & (T[:, :, 2].min(1) < z1 - 1e-6)]:
            P = cut([tuple(p) for p in t], z0, z1)
            if len(P) > 1:
                q = np.round((np.array(P)[:, :2] - lo[:2]) / res * 16).astype(np.int32)
                cv2.fillPoly(m, [q], 1, shift=4)
                cv2.polylines(m, [q], True, 1, 1, shift=4)
        c = [q[:, 0].astype(float) * res + lo[:2] for q in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0] if len(q) > 2]
        out.append(unary_union([Polygon(q).buffer(0) for q in c]).simplify(.002) if c else None)
    return out


def shape(i):
    fx, fy = B.nine(i)
    f = B.Frame(i.get("rot", 0), i["p"])

    def place(c):
        return np.c_[[fx(v) for v in c[:, 0]], [fy(v) for v in c[:, 1]]] @ f.R.T + f.o
    return [g and shapely.transform(g, place).buffer(0) for g in bands(i["id"])]


def depth(g):
    """thickness of an overlap"""
    if g.is_empty:
        return 0
    c = g.minimum_rotated_rectangle
    c = list(c.exterior.coords) if c.geom_type == "Polygon" else []
    return min(math.dist(c[0], c[1]), math.dist(c[1], c[2])) if c else 0


# ------------------------------------------------------------------------------------------------------------------------------- checks
def areas(P):
    G, out = pt.gross_areas(P), []
    for r in P["rooms"]:
        if r.get("area_printed"):
            g = r.get("area_gross") if r["kind"] in pt.OUTSIDE else G[r["id"]] + sum(G.get(i, 0) for i in r.get("area_with", []))
            out.append((r["id"], r["kind"], r["area_printed"], round(g, 1), round(g - r["area_printed"], 1), "" if r.get("area_check") is not False else "(label not checked)"))
    return out


def collisions(P, Y, eps=.006):
    """(real collisions, chairs that touch something below the table top)"""
    hard, soft = [], []
    for k, L in Y.items():
        W = [(q["id"], pt.wall_poly(q)) for q in P["walls"] + L["walls"] if pt.full_height(q)] + [(q["id"], pt.solid_poly(q)) for q in P["solids"]]
        W.append(("facade", Polygon(P["outline"]).buffer(1).difference(Polygon(P["inner"]))))
        I = [i for i in L["items"] if i["id"] != "pc_monitor"]
        S, F = [shape(i) for i in I], [B.footprint(i, .01) for i in I]
        at = lambda i: [round(q, 2) for q in i["p"]]
        for i, s, f in zip(I, S, F):
            for name, w in W:
                d = max((depth(b.intersection(w)) for b in s if b), default=0) if f.intersects(w) else 0
                if d > .002:
                    hard.append((k, i["id"], at(i), name, round(d, 3)))
        for a in range(len(I)):
            for b in range(a + 1, len(I)):
                if not F[a].intersects(F[b]):
                    continue
                r = [(depth(x.intersection(y)), z) for z, x, y in zip(BANDS, S[a], S[b]) if x and y and x.intersects(y)]
                d, z = max(r, default=(0, 0))
                if d > eps:
                    under = (I[a]["id"] in SEAT) != (I[b]["id"] in SEAT) and (I[a]["id"] in TABLE or I[b]["id"] in TABLE) and z[1] <= .7
                    (soft if under else hard).append((k, I[a]["id"], at(I[a]), I[b]["id"], at(I[b]), round(d, 3), z))
    return hard, soft


def swings(P, Y):
    """door leaves against furniture"""
    out = []
    for k, L in Y.items():
        I = [(i, B.footprint(i)) for i in L["items"] if i["id"] != "pc_monitor"]
        for d in L["doors"] + [d for d in P["doors"] if d.get("office") == k]:
            for h, cl, op in pt.door_swing(d):
                a0, a1 = (math.degrees(math.atan2(q[1] - h[1], q[0] - h[0])) for q in (cl, op))
                t, r = (a1 - a0 + 180) % 360 - 180, math.dist(h, op)
                fan = Polygon([h] + [(h[0] + r * math.cos(math.radians(a0 + t * s)), h[1] + r * math.sin(math.radians(a0 + t * s))) for s in np.linspace(0, 1, 13)])
                out += [(k, d["id"], i["id"], [round(q, 2) for q in i["p"]], round(g.intersection(fan).area, 3)) for i, g in I if g.intersects(fan) and g.intersection(fan).area > .003]
    return out


def seats(Y):
    """every chair looks at a desk or table; every desk with a laptop symbol has one monitor in front of its chair"""
    n, away, desks, alone = 0, [], 0, []
    for k, L in Y.items():
        T = [B.footprint(i) for i in L["items"] if i["id"] in TABLE]
        for i in L["items"]:
            f = B.Frame(i.get("rot", 0), i["p"])
            if i["id"] in ("chair_task", "chair_visitor", "chair_meeting"):
                n += 1
                if not any(g.contains(Point(f.B((0, .45)))) for g in T):
                    away.append((k, i["id"], [round(q, 2) for q in i["p"]], i["rot"]))
            if i["id"] in ("desk_bench", "desk_exec"):
                desks += 1
                M = [f.L(m["p"]) for m in L["items"] if m["id"] == "pc_monitor" and B.footprint(i).contains(Point(m["p"])) and abs((m["rot"] - i["rot"] + 180) % 360 - 180) < .1]
                C = [f.L(c["p"]) for c in L["items"] if c["id"] == "chair_task" and abs((c["rot"] - i["rot"] + 180) % 360 - 180) < .1 and math.dist(c["p"], i["p"]) < 1.2]
                if len(M) != 1 or not any(abs(c[0] - M[0][0]) < .3 and c[1] < 0 for c in C):
                    alone.append((k, i["id"], [round(q, 2) for q in i["p"]], f"{len(M)} monitors"))
    return n, away, desks, alone


def zones(P, Y):
    for k, L in Y.items():
        Z = [Polygon(z["poly"]) for z in L["zones"]]
        U = unary_union(Z)
        room = Polygon(next(r for r in P["rooms"] if r["id"] == k)["poly"]).difference(unary_union([pt.wall_poly(w) for w in L["walls"]]))
        yield k, len(Z), round(sum(z.area for z in Z) - U.area, 3), round(room.difference(U.buffer(.01)).area, 2), all(z.is_valid for z in Z)


# ------------------------------------------------------------------------------------------------------------------------------- raster
def ridge(f, r, side, search=.055, step=.0025):
    """distance (m) between a side (0 left, 1 bottom, 2 right, 3 top) of a rectangle in frame f and the thin line drawn there, None = no line"""
    j = side % 2
    s = np.arange(r[1 - j] + .04, r[3 - j] - .04, .01)
    if len(s) < 6:
        return None
    n = np.arange(-search - .06, search + .06 + 1e-9, step)
    p = (r[side] + 0 * s[:, None] + n, s[:, None] + 0 * n)
    x, y = p if j == 0 else p[::-1]
    q = np.stack([x, y], -1) @ f.R.T + f.o
    C = np.cumsum(np.pad(pt.sample(22, q[..., 0], q[..., 1]).astype(float), ((0, 0), (1, 0))), 1)
    g, w = int(round(.035 / step)), int(round(.012 / step))
    at = lambda i: (C[:, i + w // 2 + 1] - C[:, i - w // 2]) / (w // 2 * 2 + 1)
    i = np.arange(g + w, len(n) - g - w)
    i = i[np.abs(n[i]) <= search + 1e-9]
    R = at(i) - np.maximum(at(i - g), at(i + g))                         # darker than both sides
    v = (R > 18).mean(0) + np.clip(np.percentile(R, 75, axis=0), 0, 120) / 400
    m = int(np.argmax(v))
    if (R[:, m] > 18).mean() < .3:
        return None
    a, b = max(0, m - 3), m + 4
    u = np.clip(v[a:b] - v[a:b].min(), 0, None) + 1e-9
    return float((n[i][a:b] * u).sum() / u.sum())


def raster(P, Y):
    """distance between the JSON and the ink of page 22.  The heavy walls are drawn with a pen of up to 7 cm that reaches half its width into the
    openings, so doors are compared by the centre of the opening; the ink edges are listed as well"""
    F, out = B.frames(P), {}
    e, centre, ink = [], [], []
    for w in [w for w in P["walls"] if w["id"].startswith("L06-")] + [w for L in Y.values() for w in L["walls"]]:
        q = pt.snap_line(22, w["a"], w["b"], search=.10, t=w["t"])
        if not q or q["coverage"] < .25 or abs(q["rot"]) > 1.5:
            continue
        e.append((q["off"], w["id"]))
    out["walls"] = e
    line = {w["id"]: w for w in P["walls"] + [w for L in Y.values() for w in L["walls"]]}
    moved = {f"L06-{k}-{q[1][0]}" for k in D.FIX for q in D.FIX[k] if isinstance(q[1][0], str)}
    for o in [o for o in P["doors"] if o["id"].startswith("L06-")] + [o for L in Y.values() for o in L["doors"]]:
        w = line[o["wall"]]
        q = pt.snap_line(22, w["a"], w["b"], search=.10, t=w["t"])
        if not q or o["wall"] in moved:
            continue
        a, b = np.array(w["a"], float), np.array(w["b"], float)
        s, r = float((np.array(o["c"]) - a) @ (b - a)) / math.dist(a, b), []
        for x, t in ((s - o["w"] / 2, 0), (s + o["w"] / 2, 1)):
            g = min((g[t] for g in q["gaps"]), key=lambda v: abs(v - x), default=9)
            r += [g - x] if abs(g - x) < .12 else []
        if len(r) == 2:
            centre.append((sum(r) / 2, o["id"]))
            ink += [(v, o["id"]) for v in r]
    out["door centres"], out["door ink edges"] = centre, ink
    e = []
    for k in D.DESKS:
        for r, fr in [(q[2], q[1]) for q in D.DESKS[k] + D.CABINETS[k]] + [(q[0], "G") for q in D.TABLES.get(k, [])]:
            for side in range(4):
                v = ridge(F[fr], r, side)
                if v is not None:
                    e.append((v, f"office {k} {r} side {side}"))
    out["measured furniture edges"] = e
    return out


def near(I, id, f, r):
    """the item of a kind nearest to a drawn rectangle"""
    c = f.rect(r).centroid
    return min((i for i in I if i["id"] == id), key=lambda i: math.dist(i["p"], (c.x, c.y)))


def edges(i, f, r):
    """left, lower, right, upper edge of an item minus the drawn rectangle r of frame f"""
    h = [v / 2 for v in i["wd"]]
    q = [f.L(B.Frame(i["rot"], i["p"]).B((x * h[0], y * h[1]))) for x in (-1, 1) for y in (-1, 1)]
    x, y = [p[0] for p in q], [p[1] for p in q]
    return min(x) - r[0], min(y) - r[1], max(x) - r[2], max(y) - r[3]


def placed(P, Y):
    """how far the pieces of the JSON stand from the places measured in the drawing; pieces that give way to a column are counted apart"""
    F, desks, chairs, moved = B.frames(P), [], [], 0
    for k in D.DESKS:
        fix = {q[1] for q in D.FIX.get(k, [])}
        I = Y[f"L06-{k}"]["items"]
        for kind, fr, r, look, chair, visitors in D.DESKS[k]:
            if tuple(r[:2]) in fix:
                moved += 1
                continue
            i = near(I, f"desk_{kind}", F[fr], r)
            desks += [(v, f"office {k} desk {r}") for v in edges(i, F[fr], r)]
            for (x, y, da), id in [((*chair, 0), "chair_task")] + [(v, "chair_visitor") for v in visitors]:
                p = F[fr].B((x, y))
                chairs.append((min(math.dist(i["p"], p) for i in I if i["id"] == id), f"office {k} {id} {np.round(p, 2).tolist()}"))
        for id, fr, r, look in D.CABINETS[k]:
            if id == "desk_return" and tuple(r[:2]) not in fix:
                desks += [(v, f"office {k} return {r}") for v in edges(near(I, id, F[fr], r), F[fr], r)]
        for q in [(x, y) for _, c in D.TABLES.get(k, []) for x, y, _ in c] + [(x, y) for *_, c in D.ROUNDS.get(k, []) for x, y, _ in c]:
            chairs.append((min(math.dist(i["p"], q) for i in I if i["id"] == "chair_meeting"), f"office {k} chair_meeting {q}"))
    return {"desk edges (placed)": desks, "chairs (placed)": chairs}, moved


def main():
    P, Y = load()
    print("AREAS  room, kind, printed, drawn, difference")
    for a in areas(P):
        print("  ", *a)
    hard, soft = collisions(P, Y)
    print(f"COLLISIONS {len(hard)}")
    for c in hard:
        print("  ", *c)
    print(f"CHAIRS that touch parts below a table top: {len(soft)}, deepest {max([c[5] for c in soft], default=0) * 100:.1f} cm, "
          f"median {np.median([c[5] for c in soft] or [0]) * 100:.1f} cm; more than 5 cm: {[c for c in soft if c[5] > .05]}")
    S = swings(P, Y)
    print(f"DOOR LEAVES that touch furniture {len(S)}", *S)
    n, away, desks, alone = seats(Y)
    print(f"SEATS {n}, not at a desk or table: {away}")
    print(f"DESKS {desks}, without monitor in front of the chair: {alone}")
    for z in zones(P, Y):
        print("ZONES office %s: %d, overlap %.3f m2, not covered %.2f m2, valid %s" % z)
    N = Counter(i["id"] for L in Y.values() for i in L["items"])
    print("ITEMS", sum(N.values()), dict(N.most_common()))
    print("WALLS", {k: len(L["walls"]) for k, L in Y.items()}, "DOORS", {k: len(L["doors"]) for k, L in Y.items()})
    if "raster" in sys.argv:
        put, moved = placed(P, Y)
        print(f"DESKS with an entry in FIX (columns): {moved}")
        for k, e in {**raster(P, Y), **put}.items():
            a = np.abs([q[0] for q in e]) * 100
            print(f"RASTER {k}: {len(a)} measured, mean {a.mean():.2f} cm, 95 % {np.percentile(a, 95):.2f}, max {a.max():.2f}")
            for v, id in sorted(e, key=lambda q: -abs(q[0]))[:8]:
                print(f"     {v * 100:+.1f} cm  {id}")


if __name__ == "__main__":
    main()
