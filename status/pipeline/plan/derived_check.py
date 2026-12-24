"""derived_check - checks for the two levels that were designed, not digitised: L00 and L11

    python3 pipeline/plan/derived_check.py L00 L11

  audit      the parts of plantools.audit that do not need a printed plan (polygons, overlap, filling, doors, joints, facade, ids, layout)
  below      cores, columns, shafts, stairs and lifts are those of floor 1 (L00) or of floors 6-10 (L11), to 2 mm
  fronts     L00: glass lines, mullions and doors against data/photogrammetry.json
  pictures   L11: head houses, pergolas, screens, doors, trees, parasols, tables and planters against data/photogrammetry.json
  clashes    L11: ducts, trays, units, solar modules, walkways and walls against each other with their heights; string lights: every end has a
             support, no globe or cable in a parasol, globes 2.0 m above the floor
  furniture  known ids, inside the room, no collisions, nothing in front of doors and lifts or in their swing
  hung       pictures, screens and boards: whole back on a wall, 0.15 m between neighbours; lamps: clear of walls and columns, 2.1 m above the
             floor unless they hang over a table
  passages   narrowest width on the best way between the doors of every room; public rooms 1.20 m, back rooms 0.90 m
  reach      every room can be reached from the main entrance"""
import re
from itertools import combinations

from derived_common import *

LOW = ("rug", "lamp_", "chandelier", "lobby_leaf", "duct", "festoon")                        # flat on the floor or high above it
HUNG = ("lobby_screen", "lobby_directory", "gallery_painting", "menu_board", "tv_wall", "whiteboard", "kitchen_wall_units", "mirror_wall", "hand_dryer", "sign_")
STANDS = ("status_block", "planter", "pot", "bench", "pole", "post", "tech", "pv", "screen", "block")          # kinds of structures that stand on the floor
SEATS_ = ("chair", "stool", "armchair", "pouf", "rope_chair")
PUBLIC = ("retail", "lobby", "corridor", "meeting", "terrace")
BACK = ("utility", "management", "mamad", "wc_m", "wc_f", "wc_acc", "shaft", None)             # doors to these rooms need a way of 0.90 m
FIXED = re.compile("vanity|counter|desk|bench|kitchen|sink")            # built-in pieces kept in `symbols`; the navigation reads the same names
SMALL = .70                                                             # shelters keep the furniture of the typical floors


def plans(L):
    return [(k, v["plan"]) for k, v in L.items() if not k.startswith("_") and isinstance(v, dict) and v.get("plan")]


def standing(it):
    return not it["id"].startswith(LOW + HUNG) and it.get("z", 0) < .1


def once(f):
    """keeps the last result: walls and furniture are asked for once per room"""
    last = {}

    def g(P, L):
        k = (id(P), id(L))
        if last.get("k") != k:
            last.update(k=k, v=f(P, L))
        return last["v"]
    return g


@once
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


@once
def obstacles(P, L):
    """everything that stands on the floor"""
    F = [footprint(i, True) for _, q in plans(L) for i in q["items"] if standing(i)] + [footprint(i, True) for i in P["fixtures"] if i["id"] in CAT and standing(i)]
    F += [Polygon(s["poly"]) if s.get("poly") else Point(s["c"][:2]).buffer(s["r"]) for s in P.get("structures", []) if s["kind"] in STANDS and s.get("z0", 0) < 1.9]
    F += [LineString([q[:2] for q in s["path"]]).simplify(.001).buffer(s["size"][0] / 2, cap_style=3, join_style=2) for s in P.get("structures", []) if s["kind"] == "duct" and s["z0"] < 1.9]
    F += [Polygon(s["poly"]).buffer(0) for s in P.get("symbols", []) if s.get("poly") and FIXED.search(s["name"])]
    return unary_union([masses(P, L), *F])


def spaces(P):
    """rooms as {id: (kind, polygon)}; the parts of a roof terrace are one floor and stand under the id of the first one"""
    T = [q for q in P["rooms"] if q["kind"] == "terrace"]
    S = {q["id"]: (q["kind"], Polygon(q["poly"], q.get("holes") or [])) for q in P["rooms"] if q not in T[1:]}
    if T:
        S[T[0]["id"]] = ("terrace", unary_union([Polygon(q["poly"], q.get("holes") or []).buffer(.002, join_style=2) for q in T]))
    return S


def free_floor(P, L, r=None):
    """floor of a room (or of all rooms) without masses and standing furniture"""
    R = unary_union([g.buffer(.002, join_style=2) for i, (k, g) in spaces(P).items() if (r is None or i == r) and k != "shaft"])
    return R.difference(obstacles(P, L))


def walkable(P, L, r, room=None):
    """places where a person with the clear width 2 r can stand"""
    return free_floor(P, L, room).buffer(-r, join_style=1)


def rooms_at(P, d, w, off=.25):
    u = unit(np.array(w["b"], float) - w["a"])
    n = np.array([-u[1], u[0]])
    out, S = [], spaces(P)
    for k in (1, -1):
        q = Point(np.array(d["c"], float) + n * k * (w["t"] / 2 + off))
        out.append(next((i for i, (_, g) in S.items() if g.buffer(.05).contains(q)), None) or next((e["id"] for e in P["elevators"] if Polygon(e["shaft"]).buffer(.05).contains(q)), None))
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
    """[(room, required width, widest way that links all its doors, the two doors that are the first to lose each other)]"""
    K = links(P, L)
    kind = {i: k for i, (k, _) in spaces(P).items()}
    out = []
    for r in P["rooms"]:
        if r["kind"] in ("shaft", "stairs") or r["id"] not in kind:
            continue
        Q = []
        for d, a, b, n, e in K:
            for s, o, k in ((a, b, 1), (b, a, -1)):
                if s == r["id"] and not d.get("leads_to"):                      # a door into an enclosed corner of the room, for its staff only
                    c = np.array(d["c"], float)
                    Q.append((d["id"], LineString([c + n * k * (e + .02), c + n * k * (e + 1.0)]).buffer(min(d["w"], 1.2) / 2 - .02, cap_style=2), kind.get(o) in BACK))
        F = free_floor(P, L, r["id"])
        for back in (False, True):                                          # doors to back rooms need less
            S = [q for q in Q if back or not q[2]]
            if len(S) < 2 or (back and len(S) == len([q for q in Q if not q[2]])):
                continue
            lim = SMALL if r["kind"] == "mamad" else 1.20 if r["kind"] in PUBLIC and not back else .90

            def split(h):
                """a pair of doors without a way of width h between them"""
                C = pt._polys(F.buffer(-h / 2))
                grow = [c.buffer(h / 2 + .01) for c in C]
                for (i, a, _), (j, b, _) in combinations(S, 2):
                    if not any(c.intersects(a) and c.intersects(b) for c in grow):
                        return i, j
                return None
            lo, hi, bad = .3, 3.0, None
            if split(hi) is None:
                out.append((r["id"], lim, hi, None))
                continue
            while hi - lo > .012:
                m = (lo + hi) / 2
                q = split(m)
                lo, hi, bad = (m, hi, bad) if q is None else (lo, m, q)
            out.append((r["id"], lim, round(lo, 2), bad))
    return out


def merge_deck(Q, kind, deck):
    """the parts of a roof terrace share one list of furniture, so that pieces on both sides of a dividing line are compared"""
    out = [(k, q) for k, q in Q if kind.get(k) != "terrace"]
    T = [q for k, q in Q if kind.get(k) == "terrace"]
    return out + ([(deck, {n: [e for q in T for e in q[n]] for n in ("walls", "doors", "items")})] if T else [])


def furniture(P, L):
    bad, n = [], 0
    M = masses(P, L)
    R = {i: g for i, (_, g) in spaces(P).items()}
    Z = door_zones(P, L)
    fixed = unary_union([Polygon(s["poly"]).buffer(0) for s in P.get("symbols", []) if s.get("poly") and FIXED.search(s["name"])])
    S = {q["id"]: q["kind"] for q in P["rooms"]}
    deck = next((i for i, (k, _) in spaces(P).items() if k == "terrace"), None)
    for k, q in merge_deck(plans(L), S, deck):
        room = R.get(k)
        if room is None:
            bad.append(f"{k}: no such room")
            continue
        G = [(i, footprint(i, True)) for i in q["items"] if i["id"] in CAT]
        bad += [f"{k}: {i['id']} is not in the catalogue" for i in q["items"] if i["id"] not in CAT]
        n += len(G)
        inside = room.difference(M).buffer(.012, join_style=2)
        for i, g in G:
            if i["id"].startswith(HUNG):
                b = Point(i["p"])
                if room.buffer(.10).distance(b) > 0 or M.distance(b) > .20:
                    bad.append(f"{k}: {i['id']} at {np.round(i['p'], 2)} hangs on no wall")
                continue
            if i["id"].startswith(LOW):
                if not room.buffer(.02).contains(Point(i["p"])):
                    bad.append(f"{k}: {i['id']} at {np.round(i['p'], 2)} is outside")
                continue
            o = g.difference(inside).area
            if o > .003:
                bad.append(f"{k}: {i['id']} at {np.round(i['p'], 2)} stands {o:.3f} m2 in a wall or outside")
            if standing(i) and g.intersection(fixed).area > .03:
                bad.append(f"{k}: {i['id']} at {np.round(i['p'], 2)} stands {g.intersection(fixed).area:.3f} m2 in a built-in piece")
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
            if any(p["id"].startswith("parasol") and ("table" in o["id"] or "dining" in o["id"]) for p, o in ((i, j), (j, i))):          # its pole goes through the table
                continue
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


def hung(P, L):
    bad, n, W, C = [], 0, [], []
    M = masses(P, L)
    I = L["_common"]["items"]
    under = unary_union([footprint(i) for i in I if "table" in i["id"] or "counter" in i["id"]] or [Polygon()])
    for i in I:
        c = CAT.get(i["id"], {})
        k, z = i.get("s", 1), i.get("z", 0)
        at = f"{i['id']} at {np.round(i['p'], 2)}"
        if c.get("mount") == "ceiling":
            n += 1
            low = z - k * -(c["bbox"][0][2] if c.get("bbox") else -c["size"][2])
            g = footprint(i)
            if "z" not in i:
                bad.append(f"{at} has no height")
            elif low < 2.1 and not under.contains(Point(i["p"])):
                bad.append(f"{at} hangs {low:.2f} m above the floor")
            if low < 3.5 and g.intersection(M).area > .003:
                bad.append(f"{at} reaches into a wall or a column")
        elif c.get("mount") == "wall" and i["id"].startswith(HUNG):
            n += 1
            a, w = math.radians(i["rot"]), (i.get("wd") or [c["size"][0] * k])[0]
            ends = [np.array(i["p"]) + e * (w / 2 - .02) * np.array([math.cos(a), math.sin(a)]) for e in (-1, 1)]
            if max(M.distance(Point(p)) for p in ends) > .20:
                bad.append(f"{at} reaches beyond its wall")
            W.append((at, i["rot"], LineString(ends)))
    for (a, r, g), (b, q, h) in combinations(W, 2):
        if r == q and g.distance(h) < .19 - 1e-6:
            bad.append(f"{a} and {b} hang {max(0, g.distance(h) - .04):.2f} m apart")
    return n, bad


def pictures(P, L):
    """the roof garden against the measurements in the renders: hard lines in metres, soft things in multiples of their stated error"""
    G = json.loads((DATA / "photogrammetry.json").read_text())["roof"]
    S = {s["id"]: s for s in P["structures"]}
    D = {d["id"]: d for d in P["doors"]}
    I = L["_common"]["items"]
    B, bad, line, soft = lambda i: Polygon(S[i]["poly"]).bounds, [], [], []
    for a, b in (("canopy-A", G["canopies"]["A"]["outline"]), ("canopy-B", G["canopies"]["B"]["outline"]), ("roof-A_upper", G["blocks"]["A_upper"]["roof_rim"]), ("roof-A_lower", G["blocks"]["A_lower"]["roof_rim"]), ("roof-B", G["blocks"]["B"]["walls"])):
        line += [(a, abs(p - q)) for p, q in zip(B(a), Polygon(b).bounds)]
    for a, k in (("head-house-A_upper", "A_upper"), ("head-house-A_lower", "A_lower"), ("head-house-B", "B")):
        line += [(a, abs(p - q)) for i, (p, q) in enumerate(zip(B(a), Polygon(G["blocks"][k]["walls"]).bounds)) if (k, i) != ("A_upper", 3)]          # its rear is not visible, the bay of the lift hall stands out there
    w = {q["id"]: q for q in P["walls"]}
    for a, b in ((w["L11-screen"], G["blocks"]["screen_wall"]["line"][:2]), (w["L11-screen-E"], G["blocks"]["screen_wall"]["line"][1:])):
        line += [("white screen", LineString([a["a"], a["b"]]).distance(Point(p))) for p in b]
    for i, k, ax in (("L11-d-entrance", "B_entrance", 0), ("L11-d-wc", "A_front", 0), ("L11-d-pier", "A_pier", 0), ("L11-d-cup", "A_passage", 0)):
        line.append((i, abs(D[i]["c"][ax] - sum(G["doors"][k]["x"]) / 2)))
    rail = [w[f"L11-rail-{i}"] for i in range(1, 6)]
    line += [("balustrade", min(LineString([q["a"], q["b"]]).distance(Point(p)) for q in rail)) for p in G["outline_free_edges"]["front_balustrade"] + G["outline_free_edges"]["slot_setback"]]
    stand = [np.array(s["trunk"]) for s in P["structures"] if s.get("trunk")]
    crowns = [np.array(s["c"][:2]) for s in P["structures"] if s.get("trunk")]
    for q in G["trees"]:
        soft.append((f"tree {q['xy']}", min(math.dist(q["xy"], p) for p in stand + crowns) / q["sigma"]))
    of = lambda *k: [i["p"] for i in I if i["id"].startswith(k)] + [Polygon(s["poly"]).centroid.coords[0] for s in P["symbols"] if s["name"].startswith(k)]
    for q in G["parasols_open"] + G["tower_terrace"]["parasols_open"]:
        soft.append((f"parasol {q['xy']}", min(math.dist(q["xy"], p) for p in of("parasol")) / q["sigma"]))
    for k in ("front_tables", "wall_dining", "middle_dining"):
        for c in G["furniture"][k]["centres"]:
            soft.append((f"{k} {c}", min(math.dist(c, p) for p in of("round_table", "cafe_table", "roof_dining")) / G["furniture"][k]["sigma"]))
    soft.append(("bar", math.dist(np.mean(G["furniture"]["bar"]["outline"], 0), np.mean([p for s in P["symbols"] if s["name"].startswith("bar_counter") for p in s["poly"]] + of("roof_bar"), 0)) / G["furniture"]["bar"]["xy_sigma"]))
    soft.append(("sofa", min(math.dist(G["furniture"]["green_sofa"]["xy"], p) for p in of("roof_sofa")) / G["furniture"]["green_sofa"]["sigma"]))
    pots = [s for s in P["solids"] if s["kind"] == "planter"]
    for q in G["planters"]["second_row_pots"]:
        soft.append((f"pot {q['xy']}", min(Point(q["xy"]).distance(pt.solid_poly(s).centroid) for s in pots) / q["sigma"]))
    e, k = np.array([v for _, v in line]), np.array([v for _, v in soft])
    bad += [f"{i}: {v:.2f} m from its measured line" for i, v in line if v > .60]
    far = [f"{i} {v:.1f}" for i, v in soft if v > 3]
    return len(line) + len(soft), bad, f"lines rms {np.sqrt((e ** 2).mean()):.2f} m, max {e.max():.2f} m ({len(e)}); soft things median {np.median(k):.1f} sigma, {int((k <= 2).sum())} of {len(k)} within 2 sigma" + (f", beyond 3: {', '.join(far)}" if far else "")


def clashes(P, L):
    S, bad, A, n = P["structures"], [], [], 0
    of = lambda *k: [s for s in S if s["kind"] in k]
    for s in of("tech", "duct", "tray", "pv", "walkway"):
        w = s["size"] if s["kind"] == "duct" else (s.get("w"), 0)
        if "path" not in s:
            A.append((s["id"], s["kind"], pt.solid_poly(s), s["z0"], s["z1"]))
        for a, b in zip(s.get("path", []), s.get("path", [])[1:]):
            if a[:2] == b[:2]:                                                # a riser: its width lies along x
                A.append((s["id"], "duct", box(a[0] - w[0] / 2, a[1] - w[1] / 2, a[0] + w[0] / 2, a[1] + w[1] / 2), min(a[2], b[2]), max(a[2], b[2]) + w[1] / 2))
            else:
                z = (s["z0"], 2.0 if s["kind"] == "walkway" else s["z1"]) if len(a) < 3 else (min(a[2], b[2]) - w[1] / 2, max(a[2], b[2]) + w[1] / 2)
                A.append((s["id"], s["kind"], LineString([a[:2], b[:2]]).buffer(w[0] / 2, cap_style=2), *z))
    A += [(w["id"], "wall", pt.wall_poly(w), 0, w.get("h") or 3.48) for w in P["walls"]]
    for (i, k, g, a0, a1), (j, m, h, b0, b1) in combinations(A, 2):
        if i == j or k == m in ("wall", "walkway", "tray"):
            continue
        n += 1
        if min(a1, b1) - max(a0, b0) > .005 and g.intersection(h).area > .001:
            bad.append(f"{i} and {j} meet at {np.round(g.intersection(h).centroid.coords[0], 2)}")
    wall = unary_union([g for _, k, g, _, _ in A if k == "wall"] + [Polygon(s["poly"]) for s in of("post", "head_house")])
    rim = unary_union([Polygon(s["poly"]).exterior for s in of("pergola")])
    cloth = [(np.array(i["p"]), i.get("s", 1)) for i in L["_common"]["items"] if i["id"].startswith("parasol")]
    for s in of("festoon"):
        for x, y, z in s["anchors"]:
            q, n = Point(x, y), n + 1
            tree = any(math.dist(k["c"], (x, y)) <= k["r"] and k["z0"] < z <= k["z1"] for k in of("tree", "blossom"))
            if not (tree or any(math.dist(k["c"], (x, y)) < .1 and z < k["z1"] for k in of("pole")) or wall.distance(q) < .21 or (rim.distance(q) < .15 and 3.3 < z < 3.5)):          # .21: the timber stands .18 in front of the wall
                bad.append(f"{s['id']} has no support at {[x, y, z]}")
        for p in s["path"]:
            low = p[2] - .05 - 2 * s["globe_r"]
            for c, k in cloth:                                                # cloth from 2.56 m in the middle down to 2.12 m at the corners, 1.482 m out
                r = math.dist(c, p[:2])
                if r < 1.5 * k and 2.0 * k < p[2] and low < (2.62 - .297 * r / k) * k + .05:
                    bad.append(f"{s['id']} lies in the parasol at {c} near {p}")
            if low < 2.0 and wall.distance(Point(p[:2])) > .3:
                bad.append(f"{s['id']} hangs {low:.2f} m above the floor at {p[:2]}")
            n += 1
    return n, bad


def reach(P, L):
    K = links(P, L)
    main = next((a for d, a, b, *_ in K if d["kind"] == "revolving"), None) or next((r["id"] for r in P["rooms"] if r["kind"] == "terrace"), None)
    seen, todo = {main}, [main]
    cut = {frozenset(q) for q in ()}
    by = {w["id"]: w for w in P["walls"]}
    E = [(a, b) for d, a, b, *_ in K if a and b] + [tuple(rooms_at(P, d, by[d["wall"]])[0]) for d in P["doors"] if d.get("leaf") == "cupboard" and d.get("wall") in by] + [(a["id"], b["id"]) for a, b in combinations(P["rooms"], 2) if a["kind"] not in ("shaft", "utility", "stairs") and b["kind"] not in ("shaft", "utility", "stairs") and
                                                    Polygon(a["poly"]).buffer(.01).intersection(Polygon(b["poly"]).buffer(.01)).difference(masses(P, L)).area > .02 and frozenset((a["id"], b["id"])) not in cut]
    while todo:
        q = todo.pop()
        for a, b in E:
            for s, t in ((a, b), (b, a)):
                if s == q and t not in seen:
                    seen.add(t)
                    todo.append(t)
    lost = [r["id"] for r in P["rooms"] if r["id"] in spaces(P) and r["id"] not in seen and r["kind"] not in ("shaft",) and not (r["kind"] == "utility" and (r.get("area_poly") or 9) < 3.7)]
    return len(seen), [f"{r} cannot be reached" for r in lost]


def check(level, P=None, L=None):
    P = P or json.loads((DATA / f"plan/{level}.json").read_text())
    L = L or json.loads((DATA / f"layouts/{level}.json").read_text())
    out = []
    pt.check_dims, pt.labels = (lambda *a, **k: []), (lambda *a, **k: [])
    Q = json.loads(json.dumps(P))
    if Q["rooms"]:
        Q["rooms"][0] = {**Q["rooms"][0], "kind": "office"}                  # the filling check only counts on levels with offices
        Q["rooms"] += [{"id": s["id"], "kind": "kerb", "poly": s["poly"], "area_poly": None} for s in P.get("structures", []) if s["kind"] == "kerb"]
    for w in Q["walls"]:
        if w.get("louvred"):                                                 # lower than a storey, but it closes the room
            w.pop("h")
    A = pt.audit(level, Q, {k: v for k, v in L.items() if not k.startswith("_")}, verbose=False)
    for k, c in A["checks"].items():
        if k not in ("dims", "areas", "labels"):
            out.append((k, c["pass"], c["detail"], c["note"]))
    n, bad = below(level, P)
    out.append(("below", n - len(bad), bad, ""))
    if level == "L00":
        n, bad, note = fronts(P)
        out.append(("fronts", n - len(bad), bad, note))
    if level == "L11":
        n, bad, note = pictures(P, L)
        out.append(("pictures", n - len(bad), bad, note))
        n, bad = clashes(P, L)
        out.append(("clashes", n - len(bad), bad, ""))
    n, bad = furniture(P, L)
    out.append(("furniture", n, bad, ""))
    n, bad = hung(P, L)
    out.append(("hung", n - len(bad), bad, ""))
    H = passages(P, L)
    bad = [f"{r}: {h:.2f} m between {' and '.join(q)}, {lim:.2f} wanted" for r, lim, h, q in H if h < lim - .013]
    pub, back = [(h, r) for r, lim, h, _ in H if lim == 1.20], [(h, r) for r, lim, h, _ in H if lim == .90]
    out.append(("passages", len(H) - len(bad), bad, ", ".join(f"narrowest {t} way {min(q)[0]:.2f} m ({min(q)[1]})" for t, q in (("public", pub), ("back", back)) if q)))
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
