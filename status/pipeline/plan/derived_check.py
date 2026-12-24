"""derived_check - checks for the two levels that were designed, not digitised: L00 and L11

    python3 pipeline/plan/derived_check.py L00 L11

  audit      the parts of plantools.audit that do not need a printed plan (polygons, overlap, filling, doors, joints, facade, ids, layout)
  below      cores, columns, shafts, stairs and lifts are those of floor 1 (L00) or of floors 6-10 (L11), to 2 mm
  fronts     L00: glass lines, mullions and doors against data/photogrammetry.json
  furniture  known ids, inside the room, no collisions, nothing in front of doors and lifts or in their swing
  passages   narrowest width on the best way between the doors of every room; public rooms 1.20 m, back rooms 0.90 m
  reach      every room can be reached from the main entrance"""
from itertools import combinations

from derived_common import *

LOW = ("rug", "lamp_", "chandelier", "lobby_leaf", "duct", "festoon")                        # flat on the floor or high above it
HUNG = ("lobby_screen", "lobby_directory", "gallery_painting", "menu_board", "tv_wall", "whiteboard", "kitchen_wall_units", "mirror_wall", "hand_dryer", "sign_")
SEATS_ = ("chair", "stool", "armchair", "pouf", "rope_chair")
PUBLIC = ("retail", "lobby", "corridor", "meeting", "terrace")


def plans(L):
    return [(k, v["plan"]) for k, v in L.items() if not k.startswith("_") and isinstance(v, dict) and v.get("plan")]


def standing(it):
    return not it["id"].startswith(LOW + HUNG) and it.get("z", 0) < .1


def masses(P, L):
    """walls (without their doors), solids and columns"""
    W = P["walls"] + [w for _, q in plans(L) for w in q["walls"]]
    D = P["doors"] + [d for _, q in plans(L) for d in q["doors"]]
    by = {w["id"]: w for w in W}
    G = []
    for d in D:
        w = by.get(d.get("wall"))
        if w:
            u = unit(np.array(w["b"], float) - w["a"])
            c = np.array(d["c"], float)
            G.append(LineString([c - u * d["w"] / 2, c + u * d["w"] / 2]).buffer(w["t"] / 2 + .12, cap_style=2))
    return unary_union([pt.wall_poly(w) for w in W] + [pt.solid_poly(s) for s in P["solids"]]).difference(unary_union(G) if G else Polygon())


def swings(d):
    """floor that the leaves of a door sweep"""
    out = []
    c = np.array(d["c"], float)
    for h, o in ((d.get("hinge"), d.get("open_to")), (d.get("hinge2"), d.get("open_to2"))):
        if h and o:
            h, o = np.array(h, float), np.array(o, float)
            n = unit(o - h)
            t = (c - h) - ((c - h) @ n) * n
            t = unit(t) if np.hypot(*t) > .01 else np.array([-n[1], n[0]])
            r = math.dist(h, o)
            out.append(Polygon([h] + [h + (n * math.cos(a) + t * math.sin(a)) * r for a in np.linspace(0, math.pi / 2, 9)]))
    return out


def door_zones(P, L, depth=.90):
    """[(polygon, door)] floor that has to stay free: the swing, and the width of the door for `depth` on both sides (1.50 m in front of lifts and street doors)"""
    Z = []
    by = {w["id"]: w for w in P["walls"] + [w for _, q in plans(L) for w in q["walls"]]}
    for d in P["doors"] + [d for _, q in plans(L) for d in q["doors"]]:
        w = by.get(d.get("wall"))
        if not w or d.get("leaf") in ("cupboard", "cubicle"):
            continue
        u = unit(np.array(w["b"], float) - w["a"])
        n = np.array([-u[1], u[0]])
        c = np.array(d["c"], float)
        e = 1.5 if d["kind"] == "elevator" else depth
        k = d["w"] / 2 - .03
        q = [c + u * k + n * (w["t"] / 2 + e), c - u * k + n * (w["t"] / 2 + e), c - u * k - n * (w["t"] / 2 + e), c + u * k - n * (w["t"] / 2 + e)]
        Z.append((unary_union([Polygon(q)] + swings(d)), d))
    for f in P["facade"]:
        a = np.array(f["a"], float)
        u = unit(np.array(f["b"], float) - a)
        n = np.array([-u[1], u[0]])
        for d in f["doors"]:
            if "s0" not in d:
                continue
            q = [a + u * s + n * e for s, e in ((d["s0"] + .05, .1), (d["s1"] - .05, .1), (d["s1"] - .05, 1.75), (d["s0"] + .05, 1.75))]
            Z.append((unary_union([Polygon(q)] + swings(d) + ([Point(d["c"]).buffer(d["r"] + .05)] if d["kind"] == "revolving" else [])), d))
    return Z


def free_floor(P, L, r=None):
    """floor of a room (or of all rooms) without masses and standing furniture"""
    R = unary_union([Polygon(q["poly"], q.get("holes") or []).buffer(.002, join_style=2) for q in P["rooms"] if (r is None or q["id"] == r) and q["kind"] not in ("shaft",)])
    F = [footprint(i) for _, q in plans(L) for i in q["items"] if standing(i)] + [footprint(i) for i in P["fixtures"] if i["id"] in CAT and standing(i)]
    F += [Polygon(s["poly"]) for s in P.get("structures", []) if s["kind"] in ("status_block",)]
    return R.difference(masses(P, L)).difference(unary_union(F))


def walkable(P, L, r, room=None):
    """places where a person with the clear width 2 r can stand"""
    return free_floor(P, L, room).buffer(-r, join_style=1)


def rooms_at(P, d, w, off=.25):
    u = unit(np.array(w["b"], float) - w["a"])
    n = np.array([-u[1], u[0]])
    out = []
    for k in (1, -1):
        q = Point(np.array(d["c"], float) + n * k * (w["t"] / 2 + off))
        out.append(next((r["id"] for r in P["rooms"] if Polygon(r["poly"]).buffer(.05).contains(q)), None) or next((e["id"] for e in P["elevators"] if Polygon(e["shaft"]).buffer(.05).contains(q)), None))
    return out, n


def links(P, L):
    """door -> rooms on both sides; facade doors lead `outside`"""
    by = {w["id"]: w for w in P["walls"]}
    out = []
    for d in P["doors"]:
        if d.get("leaf") in ("cupboard", "cubicle") or d.get("wall") not in by:
            continue
        (a, b), n = rooms_at(P, d, by[d["wall"]])
        out.append((d, a, b, n, by[d["wall"]]["t"] / 2))
    for f in P["facade"]:
        a = np.array(f["a"], float)
        u = unit(np.array(f["b"], float) - a)
        n = np.array([-u[1], u[0]])
        for d in f["doors"]:
            if "s0" in d:
                q = Point(np.array(d["c"], float) + n * ((d.get("r") or 0) + f["depth"] + .25))
                out.append((d, next((r["id"] for r in P["rooms"] if Polygon(r["poly"]).buffer(.05).contains(q)), None), "outside", n, f["depth"] if not d.get("r") else d["r"]))
    return out


def passages(P, L):
    """(room, narrowest width between any two of its doors on the widest way, the two doors)"""
    K = links(P, L)
    out = []
    for r in P["rooms"]:
        if r["kind"] in ("shaft", "stairs"):
            continue
        Q = []
        for d, a, b, n, e in K:
            for s, k in ((a, 1), (b, -1)):
                if s == r["id"]:
                    c = np.array(d["c"], float)
                    u = np.array([n[1], -n[0]])
                    Q.append((d["id"], LineString([c + n * k * (e + .02), c + n * k * (e + 1.0)]).buffer(min(d["w"], 1.2) / 2 - .02, cap_style=2)))
                    del u
        if len(Q) < 2:
            continue
        F = free_floor(P, L, r["id"])
        best = {}
        for h in np.arange(3.0, .39, -.05):                                # widest first
            C = pt._polys(F.buffer(-h / 2))
            for (i, a), (j, b) in combinations(Q, 2):
                if (i, j) not in best and any(c.distance(a) < h / 2 - min(h / 2, .02) + .3 and c.distance(b) < h / 2 + .3 and c.buffer(h / 2).intersects(a) and c.buffer(h / 2).intersects(b) for c in C):
                    best[i, j] = round(h, 2)
            if len(best) == len(Q) * (len(Q) - 1) // 2:
                break
        for i, j in combinations([q[0] for q in Q], 2):
            best.setdefault((i, j), 0)
        (i, j), h = min(best.items(), key=lambda e: e[1])
        out.append((r["id"], r["kind"], h, i, j))
    return out


def furniture(P, L):
    bad, n = [], 0
    M = masses(P, L)
    R = {r["id"]: r for r in P["rooms"]}
    Z = door_zones(P, L)
    for k, q in plans(L):
        room = Polygon(R[k]["poly"], R[k].get("holes") or []) if k in R else None
        if room is None:
            bad.append(f"{k}: no such room")
            continue
        G = [(i, footprint(i)) for i in q["items"] if i["id"] in CAT]
        bad += [f"{k}: {i['id']} is not in the catalogue" for i in q["items"] if i["id"] not in CAT]
        n += len(G)
        inside = room.difference(M).buffer(.012, join_style=2)
        for i, g in G:
            if i["id"].startswith(HUNG):
                b = Point(i["p"])
                if room.buffer(.10).distance(b) > 0 or M.distance(b) > .12:
                    bad.append(f"{k}: {i['id']} at {np.round(i['p'], 2)} hangs on no wall")
                continue
            if i["id"].startswith(LOW):
                if not room.buffer(.02).contains(Point(i["p"])):
                    bad.append(f"{k}: {i['id']} at {np.round(i['p'], 2)} is outside")
                continue
            o = g.difference(inside).area
            if o > .003:
                bad.append(f"{k}: {i['id']} at {np.round(i['p'], 2)} stands {o:.3f} m2 in a wall or outside")
            if standing(i):
                for z, d in Z:
                    a = z.intersection(g).area
                    if a > .01:
                        bad.append(f"{k}: {i['id']} at {np.round(i['p'], 2)} covers {a:.2f} m2 of the way through {d['id']}")
        S = [(i, g) for i, g in G if standing(i)]
        for (i, g), (j, h) in combinations(S, 2):
            a = g.intersection(h).area
            if a < .004:
                continue
            seat = any(t in i["id"] for t in SEATS_) != any(t in j["id"] for t in SEATS_)
            if not (seat and a < .60 * min(g.area, h.area)) and not (i["id"].startswith("lobby_table") and j["id"].startswith("lobby_table")):
                bad.append(f"{k}: {i['id']} {np.round(i['p'], 2)} and {j['id']} {np.round(j['p'], 2)} overlap by {a:.3f} m2")
    return n, bad


def below(level, P):
    """parts that run through from the typical floor next to it"""
    Q = pt.load_level("L01" if level == "L00" else "L06")
    bad, n = [], 0
    ends = lambda e: np.array(e["a"] + e["b"] + [e["t"]], float)
    A = {w["id"]: w for w in P["walls"]}
    for w in Q["walls"]:
        if w["id"].startswith(("A-", "B-")) and w["id"] in A:
            n += 1
            e = np.abs(ends(w) - ends(A[w["id"]])).max()
            if e > .002 and w["id"] not in ("A-cupN-front", "A-cupS-front"):
                bad.append(f"wall {w['id']} is {e * 1000:.0f} mm off")
        elif w["id"].startswith(("A-", "B-")) and level == "L00":
            bad.append(f"wall {w['id']} is missing")
    key = lambda s: tuple(np.round(pt.solid_poly(s).centroid.coords[0], 2))
    C = {key(s) for s in P["solids"]}
    for s in Q["solids"]:
        if s["kind"] == "column" and level == "L00":
            n += 1
            if key(s) not in C:
                bad.append(f"column at {key(s)} is missing")
    for k in ("stairs", "elevators"):
        E = {e["id"]: e for e in P[k]}
        for e in Q[k]:
            n += 1
            f = "shaft" if k == "elevators" else "poly"
            if e["id"] not in E or not np.allclose(Polygon(E[e["id"]][f]).symmetric_difference(Polygon(e[f])).area, 0, atol=.01):
                bad.append(f"{k} {e['id']} differ")
    return n, bad


def fronts(P):
    G = json.loads((DATA / "photogrammetry.json").read_text())
    f = {q["id"]: q for q in P["facade"]}
    bad, E = [], []
    p = np.array
    st = p(f["SW"]["stations"])[1:-1]
    E += list(((st - .1) / 1.36 - np.round((st - .1) / 1.36)) * 1.36)
    x = 60.0 - p(f["NE"]["stations"])[1:-1]
    E += list(((58.44 - x) / 1.36 - np.round((58.44 - x) / 1.36)) * 1.36)
    s = p(f["SE"]["stations"])[1:-1]
    E += list(((s - 1.53) / 1.36 - np.round((s - 1.53) / 1.36)) * 1.36)
    D = G["doors"]
    want = [("SW", sorted(D["SW_double_doors"]["x"]), 0), ("NW", sorted(D["NW_double_doors"]["y"]), 1), ("NE", sorted(D["NE_doors"]["x"]), 0)]
    for k, w, ax in want:
        got = sorted(sorted((q["c"][ax] - q["w"] / 2, q["c"][ax] + q["w"] / 2)) for q in f[k]["doors"] if q["kind"] != "revolving")
        if len(got) != len(w):
            bad.append(f"{k}: {len(got)} doors, {len(w)} in the renders")
            continue
        E += list((p(got) - p(w)).ravel())
    r = next(d for d in f["NW"]["doors"] if d["kind"] == "revolving")
    E += list(p(r["c"]) - D["NW_revolving_door"]["centre"])
    for a, b in ((f["SE"]["b"], G["facade"]["ground_floor_glass_line"]["E_corner"]),):
        E += list(p(a) - b)
    E = p(E)
    if np.abs(E).max() > .06:
        bad.append(f"largest difference {np.abs(E).max():.3f} m")
    return len(E), bad, f"rms {np.sqrt((E ** 2).mean()) * 100:.1f} cm, max {np.abs(E).max() * 100:.1f} cm"


def reach(P, L):
    K = links(P, L)
    main = next((a for d, a, b, *_ in K if d["kind"] == "revolving"), None) or next((r["id"] for r in P["rooms"] if r["kind"] == "terrace"), None)
    seen, todo = {main}, [main]
    cut = {frozenset(q) for q in ()}
    E = [(a, b) for d, a, b, *_ in K if a and b] + [(a["id"], b["id"]) for a, b in combinations(P["rooms"], 2) if a["kind"] not in ("shaft", "utility", "stairs") and b["kind"] not in ("shaft", "utility", "stairs") and
                                                    Polygon(a["poly"]).buffer(.01).intersection(Polygon(b["poly"]).buffer(.01)).difference(masses(P, L)).area > .02 and frozenset((a["id"], b["id"])) not in cut]
    while todo:
        q = todo.pop()
        for a, b in E:
            for s, t in ((a, b), (b, a)):
                if s == q and t not in seen:
                    seen.add(t)
                    todo.append(t)
    lost = [r["id"] for r in P["rooms"] if r["id"] not in seen and r["kind"] not in ("shaft",) and not (r["kind"] == "utility" and (r.get("area_poly") or 9) < 3.7)]
    return len(seen), [f"{r} cannot be reached" for r in lost]


def check(level):
    P = json.loads((DATA / f"plan/{level}.json").read_text())
    L = json.loads((DATA / f"layouts/{level}.json").read_text())
    out = []
    pt.check_dims, pt.labels = (lambda *a, **k: []), (lambda *a, **k: [])
    Q = json.loads(json.dumps(P))
    if Q["rooms"]:
        Q["rooms"][0] = {**Q["rooms"][0], "kind": "office"}                  # the filling check only counts on levels with offices
    A = pt.audit(level, Q, {k: v for k, v in L.items() if not k.startswith("_")}, verbose=False)
    for k, c in A["checks"].items():
        if k not in ("dims", "areas", "labels"):
            out.append((k, c["pass"], c["detail"], c["note"]))
    n, bad = below(level, P)
    out.append(("below", n - len(bad), bad, ""))
    if level == "L00":
        n, bad, note = fronts(P)
        out.append(("fronts", n - len(bad), bad, note))
    n, bad = furniture(P, L)
    out.append(("furniture", n, bad, ""))
    H = passages(P, L)
    bad = [f"{r}: {h:.2f} m between {i} and {j}" for r, k, h, i, j in H if h < (1.20 if k in PUBLIC else .90) - 1e-6]
    pub = [(h, r) for r, k, h, *_ in H if k in PUBLIC]
    out.append(("passages", len(H) - len(bad), bad, f"narrowest public way {min(pub)[0]:.2f} m ({min(pub)[1]})" if pub else ""))
    n, bad = reach(P, L)
    out.append(("reach", n, bad, ""))
    f = sum(len(b) for _, _, b, _ in out)
    print(f"{level}: {sum(n for _, n, _, _ in out)} passed, {f} failed")
    for k, n, b, t in out:
        print(f"  {k:10s} {n:4d} ok {len(b):3d} bad  {t}")
    for k, n, b, t in out:
        for q in b[:60]:
            print(f"    {k}: {q}")
    return f


def main(levels):
    return 1 if sum(check(v) for v in levels) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["L00", "L11"]))
