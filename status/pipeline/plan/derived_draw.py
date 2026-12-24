"""derived_draw - clean drawing of a level straight from its JSON files (made for L00 and L11, works for every level)

    python3 pipeline/plan/derived_draw.py L00 OUT.png [x0 y0 x1 y1] [--ppm 40] [--ids] [--check]

--ids writes the ids of doors and furniture, --check adds the clear zones in front of doors and the floor that is wide enough to walk on.
Pictures go to a scratch folder; they are for looking, nothing reads them."""
import argparse

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Arc, Circle, PathPatch, Polygon as MP  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402

from derived_common import *  # noqa: E402

FILL = dict(retail="#fbf3e6", lobby="#eef3f7", corridor="#f4f4f2", meeting="#eaf1ea", management="#eaf1ea", utility="#efefee", wc_m="#e6eef6", wc_f="#f6e9ef", wc_acc="#eee9f6", mamad="#ececec",
            stairs="#f7f7f7", shaft="#d9d9d9", terrace="#f6f2ea", office="#f5f1fa", balcony_assigned="#f1efe6", balcony_shared="#f1efe6")
INK, GLASS, WOOD, SEAT, GREEN, LAMP = "#2b2f36", "#4aa3c7", "#e7d3b4", "#c9d4dc", "#9cc08a", "#d98a1f"


def poly_patch(ax, g, **k):
    for p in pt._polys(g):
        r = [np.array(c.coords) for c in (p.exterior, *p.interiors)]
        ax.add_patch(PathPatch(MPath(np.concatenate(r), np.concatenate([[MPath.MOVETO] + [MPath.LINETO] * (len(q) - 2) + [MPath.CLOSEPOLY] for q in r])), **k))


def draw_item(ax, it, z=5, ids=False):
    id = it["id"]
    g = footprint(it)
    hung = "wall" in str(CAT[id].get("mount")) or id.startswith(("lobby_screen", "lobby_directory", "gallery_painting", "menu_board", "tv_wall", "whiteboard"))
    lamp = id.startswith(("lamp_", "chandelier", "lobby_leaf"))
    if id.startswith("rug"):
        return poly_patch(ax, g, fc="#efe6d8", ec="#d8c8ac", lw=.5, zorder=z - 1.5)
    if lamp:
        return poly_patch(ax, g, fc="none", ec=LAMP, lw=.7, ls=(0, (2, 1.5)), zorder=z + 3)
    if id.startswith("parasol"):                                             # what stands below it stays visible
        poly_patch(ax, g, fc="#ffffff", ec=INK, lw=.5, ls=(0, (5, 2)), alpha=.45, zorder=z + 2)
        return ax.plot(*it["p"], marker="o", ms=1.6, color=INK, zorder=z + 2.1)
    c = GREEN if id.startswith(("plant", "lobby_planter", "lobby_olive")) else SEAT if any(k in id for k in ("chair", "stool", "sofa", "pouf", "bench")) else "#444" if hung else WOOD
    poly_patch(ax, g, fc=c, ec=INK, lw=.45, zorder=z + (1 if hung else 0) + (.2 if "chair" in id or "stool" in id else 0))
    if any(k in id for k in ("chair", "sofa", "bench", "desk", "counter", "backbar", "shelf", "bar", "cabinet", "lockers", "tv", "fridge")) and not round_item(id):     # line at the back, so that the direction can be read
        b = np.array(g.exterior.coords)
        ax.plot(*(b[:2] + (b[2] - b[1]) * .12).T, color=INK, lw=.9 if "chair" in id else .7, zorder=z + 1.3, solid_capstyle="butt")
    if ids:
        ax.text(*it["p"], id.replace("lobby_", "").replace("retail_", ""), fontsize=3.2, ha="center", va="center", zorder=z + 6, color="#702020")


def draw_door(ax, d, z=7, ids=False):
    c = np.array(d["c"], float)
    for h, o in ((d.get("hinge"), d.get("open_to")), (d.get("hinge2"), d.get("open_to2"))):
        if not h or not o:
            continue
        h, o = np.array(h, float), np.array(o, float)
        r = math.dist(h, o)
        e = min((h + unit(q) * r for q in ((c - h) - ((c - h) @ unit(o - h)) * unit(o - h), -((c - h) - ((c - h) @ unit(o - h)) * unit(o - h)))), key=lambda q: math.dist(q, c))
        a, b = (math.degrees(math.atan2(*(q - h)[::-1])) for q in (o, e))
        if (b - a) % 360 > 180:
            a, b = b, a
        ax.plot(*np.array([h, o]).T, color=INK, lw=1.1, zorder=z)
        ax.add_patch(Arc(h, 2 * r, 2 * r, theta1=a, theta2=b, lw=.45, color=INK, zorder=z))
    if ids:
        ax.text(*c, d["id"].replace("L00-d-", ""), fontsize=3.6, color="#a03000", zorder=20, ha="center", va="center")


def draw(level, out, region=None, ppm=40, ids=False, check=False, P=None, L=None, title=None):
    P = P or json.loads((DATA / f"plan/{level}.json").read_text())
    L = L if L is not None else json.loads(f.read_text()) if (f := DATA / f"layouts/{level}.json").exists() else {}
    x0, y0, x1, y1 = region or (-3.5, -3.5, 74, 42.5)
    fig = plt.figure(figsize=((x1 - x0) * ppm / 200, (y1 - y0) * ppm / 200), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.axis("off")
    O = Polygon(P["outline"])
    poly_patch(ax, Polygon((P.get("slab") or {}).get("outer") or P["outline"]), fc="#fafafa", ec="#b9b9b9", lw=.5, zorder=0)
    for r in P["rooms"]:
        poly_patch(ax, Polygon(r["poly"], r.get("holes") or []), fc=FILL.get(r["kind"], "#fff"), ec="none", zorder=1)
    for s in P.get("structures", []):
        structure(ax, s)
    for x in np.arange(math.ceil(x0 / 5) * 5, x1, 5):
        ax.plot([x, x], [y0, y1], color="#c8c8c8", lw=.25, zorder=.5)
        ax.text(x, y0 + .25, f"{x:.0f}", fontsize=5, color="#8a8a8a", ha="center")
    for y in np.arange(math.ceil(y0 / 5) * 5, y1, 5):
        ax.plot([x0, x1], [y, y], color="#c8c8c8", lw=.25, zorder=.5)
        ax.text(x0 + .15, y, f"{y:.0f}", fontsize=5, color="#8a8a8a", va="center")
    # walls with their openings
    W = P["walls"] + [w for k, v in L.items() if not k.startswith("_") for w in (v.get("plan") or {}).get("walls", [])]
    D = P["doors"] + [d for k, v in L.items() if not k.startswith("_") for d in (v.get("plan") or {}).get("doors", [])]
    by = {w["id"]: w for w in W}
    gaps = []
    for d in D:
        w = by.get(d.get("wall"))
        if w:
            u = unit(np.array(w["b"], float) - w["a"])
            c = np.array(d["c"], float)
            gaps.append(LineString([c - u * d["w"] / 2, c + u * d["w"] / 2]).buffer(w["t"] / 2 + .09, cap_style=2))
    gap = unary_union(gaps) if gaps else Polygon()
    solid = unary_union([pt.wall_poly(w) for w in W if w["kind"] not in ("partition_glass", "parapet") and not (w.get("h") or 9) < 2.5] + [pt.solid_poly(s) for s in P["solids"] if s["kind"] not in ("planter", "pole")])
    win = [(f, w) for f in P["facade"] if f["kind"] == "punched" for w in f["windows"]]
    cut = [Polygon([p for s, d_ in ((w["s0"], -.02), (w["s1"], -.02), (w["s1"], f["depth"] + .02), (w["s0"], f["depth"] + .02)) for p in [run_point(f, s, d_)]]) for f, w in win]
    poly_patch(ax, solid.difference(gap).difference(unary_union(cut) if cut else Polygon()), fc="#3a3f47", ec="none", zorder=6)
    for w in W:
        if w["kind"] in ("partition_glass", "parapet") or (w.get("h") or 9) < 2.5:
            poly_patch(ax, pt.wall_poly(w).difference(gap), fc=GLASS if w["kind"] == "partition_glass" or w.get("glass") else "#9aa0a6", ec="none", zorder=6.2)
    for f, w in win:
        g = f["profile"].get("glass") or f["profile"].get("guard") or [.1, .2]
        for d_ in g:
            ax.plot(*np.array([run_point(f, w["s0"], d_), run_point(f, w["s1"], d_)]).T, color=GLASS, lw=.6, zorder=6.5)
    for f in P["facade"]:
        if f["kind"] == "punched":
            continue
        q = sorted((d["s0"], d["s1"]) for d in f["doors"] if "s0" in d)
        edge, pieces = 0., []
        for a, b in q + [(math.dist(f["a"], f["b"]),) * 2]:
            if a > edge:
                pieces.append((edge, a))
            edge = max(edge, b)
        for a, b in pieces:
            g = f["profile"]["glass"]
            poly_patch(ax, Polygon([run_point(f, a, g[0]), run_point(f, b, g[0]), run_point(f, b, g[1]), run_point(f, a, g[1])]), fc="#bfe0ee", ec=GLASS, lw=.35, zorder=6.4)
        for s in f["stations"]:
            poly_patch(ax, Polygon([run_point(f, s - .025, 0), run_point(f, s + .025, 0), run_point(f, s + .025, .225), run_point(f, s - .025, .225)]), fc=INK, ec="none", zorder=6.6)
        for d in f["doors"]:
            if d["kind"] == "revolving":
                ax.add_patch(Circle(d["c"], d["r"], fc="#ffffff", ec=INK, lw=.8, zorder=6.7))
                for a in (45, 135):
                    v = np.array((math.cos(math.radians(a)), math.sin(math.radians(a)))) * d["r"] * .93
                    ax.plot(*np.array([np.array(d["c"]) - v, np.array(d["c"]) + v]).T, color=GLASS, lw=.9, zorder=6.8)
            else:
                draw_door(ax, d, ids=ids)
    for d in D:
        draw_door(ax, d, ids=ids)
        if d["kind"] == "elevator":
            w = by[d["wall"]]
            u = unit(np.array(w["b"], float) - w["a"])
            c = np.array(d["c"], float)
            ax.plot(*np.array([c - u * d["w"] / 2, c + u * d["w"] / 2]).T, color="#888", lw=1.4, zorder=7)
    for s in P["stairs"]:
        for f in s["flights"]:
            for t in f["treads"]:
                ax.plot(*np.array(t).T, color="#777", lw=.4, zorder=3)
        f = s["flights"][0]["treads"]
        m = [np.mean(t, axis=0) for t in (f[0], f[-1])]
        ax.annotate("", m[1], m[0], arrowprops=dict(arrowstyle="->", lw=.6, color="#777"), zorder=3)
    for e in P["elevators"]:
        poly_patch(ax, Polygon(e["shaft"]), fc="#fff", ec="none", zorder=2)
        q = np.array(e["car"])
        poly_patch(ax, Polygon(e["car"]), fc="#e4e8ec", ec=INK, lw=.5, zorder=2.5)
        ax.plot(*q[[0, 2]].T, color="#999", lw=.4, zorder=2.6)
        ax.plot(*q[[1, 3]].T, color="#999", lw=.4, zorder=2.6)
        ax.text(*q.mean(0), e["id"], fontsize=5, ha="center", va="center", zorder=9)
    for s in P.get("symbols", []):
        if s.get("poly") and level == "L11":
            poly_patch(ax, Polygon(s["poly"]), fc="#c08f5c" if "bench" in s["name"] else WOOD, ec=INK, lw=.45, zorder=5)
    for f in P["fixtures"] + [i for k, v in L.items() if not k.startswith("_") for i in (v.get("plan") or {}).get("items", [])]:
        if f["id"] in CAT:
            draw_item(ax, f, ids=ids)
    if check:
        import derived_check as dc
        poly_patch(ax, dc.walkable(P, L, .60), fc="#2fa84f", ec="none", alpha=.16, zorder=4)
        for g, _ in dc.door_zones(P, L):
            poly_patch(ax, g, fc="#d03030", ec="none", alpha=.18, zorder=4)
    for r in P["rooms"]:
        a = r.get("area_poly") or 0
        if a < 4 or r["kind"] in ("shaft", "stairs"):
            continue
        q = Polygon(r["poly"])
        c = r.get("label_at") or pole(q, L, r["id"])
        big = 7.5 if a > 60 else 5.5 if a > 12 else 4
        ax.text(c[0], c[1], (r.get("name_en") or r["id"]).split(",")[0], fontsize=big, ha="center", va="bottom", zorder=12, weight="bold", color="#26323f", bbox=dict(boxstyle="round,pad=.12", fc="#ffffffcc", ec="none"))
        ax.text(c[0], c[1] - .12, f"{r['id']}  {a:.0f} m²", fontsize=big * .72, ha="center", va="top", zorder=12, color="#55606c")
    X = x1 - 13
    for i in range(10):
        ax.add_patch(MP([(X + i, y0 + 1.0), (X + i + 1, y0 + 1.0), (X + i + 1, y0 + 1.18), (X + i, y0 + 1.18)], fc=INK if i % 2 == 0 else "#fff", ec=INK, lw=.4, zorder=12))
    ax.text(X + 5, y0 + 1.35, "10 m", fontsize=6, ha="center", zorder=12)
    ax.text(x0 + .6, y1 - .9, title or f"{level}   {len(P['rooms'])} rooms, outline {O.area:.0f} m²", fontsize=9, weight="bold", color=INK, va="top")
    fig.savefig(out, facecolor="#ffffff")
    plt.close(fig)
    print(out)


def pole(q, L, rid):
    """roomy place for the label, away from the furniture"""
    it = [footprint(i) for i in (L.get(rid, {}).get("plan") or {}).get("items", []) if not i["id"].startswith(("rug", "lamp", "chandelier"))]
    free = q.difference(unary_union(it).buffer(.1)) if it else q
    b = q.bounds
    best = max(((min(free.boundary.distance(Point(x, y)), 1.6) if free.contains(Point(x, y)) else 0) - .02 * math.dist((x, y), q.centroid.coords[0]), x, y) for x in np.arange(b[0] + .2, b[2], .4) for y in np.arange(b[1] + .2, b[3], .4))
    return best[1:]


def run_point(f, s, d):
    """point s along a facade run, d behind its outer line"""
    a, b = np.array(f["a"], float), np.array(f["b"], float)
    u = unit(b - a)
    return a + u * s + np.array([-u[1], u[0]]) * d


STRUCT = dict(canopy=("#d9b98a", .25), pergola=("#c9a877", .10), deck=("#f1ebdf", 1), gravel=("#dfddd8", 1), kerb=("#ffffff", 1), planter=("#9cc08a", .85), pot=("#8fb87c", .95), tree=("#7fae6c", .40), blossom=("#e79ab4", .50), bench=("#c08f5c", 1), post=("#30343a", 1), pole=("#30343a", 1),
              pv=("#36507a", .75), tech=("#b7bcc2", .9), duct=("#8f979f", .8), tray=("#8f979f", .8), walkway=("#c9c6bf", .9), ladder=("#30343a", 1), drain=("#a9a59b", 1), sign_band=("#333", 1), parapet=("#9aa0a6", 1), tower_screen=("#cfe3ec", 1), balustrade=("#4aa3c7", .9),
              status_block=("#30343a", 1), leaf_cloud=("#d9a441", .35), light_slot=("#d98a1f", 1), wall_lamp=("#30343a", 1), light_line=("#d98a1f", .8), festoon=("#d98a1f", 1))
HIDE = ("sign", "column_cladding", "wall_cladding", "free_wall", "portal", "head_house", "cladding", "screen_wall", "louvred_screen", "steel_ribs")       # walls show them already
ORDER = {"deck": 1.2, "gravel": 1.2, "kerb": 1.2, "walkway": 1.3, "drain": 1.3, "tower_screen": 2, "duct": 5.2, "roof_sheet": 6.9, "tower_cap": 6.9, "canopy": 8, "pergola": 8, "tree": 8.2, "blossom": 8.3}


def structure(ax, s, P=None):
    c, a = STRUCT.get(s["kind"], ("#999", .4))
    z = ORDER.get(s["kind"], 5)
    if s["kind"] in HIDE:
        return
    if s["kind"] in ("roof_sheet", "tower_cap"):                           # above the plane of the drawing
        return poly_patch(ax, Polygon(s["poly"]), fc="none", ec="#8a7a5c", lw=.5, ls=(0, (6, 2, 1, 2)), zorder=z)
    if s.get("poly"):
        g = Polygon(s["poly"], s.get("holes") or [])
        poly_patch(ax, g, fc=c, ec="none" if s["kind"] in ("deck", "gravel") else INK, lw=.35, alpha=a, zorder=z)
        if s["kind"] == "deck":                                              # joints along the slabs
            x0, y0, x1, y1 = g.bounds
            for y in np.arange(s["origin"][1] - 60 * s["slab"][1], y1, s["slab"][1]):
                l = LineString([(x0, y), (x1, y)]).intersection(g) if y > y0 else LineString()
                for q in getattr(l, "geoms", [l]):
                    if q.geom_type == "LineString" and not q.is_empty:
                        ax.plot(*np.array(q.coords).T, color="#d9d1c0", lw=.18, zorder=z + .01)
        if s["kind"] == "pergola":
            poly_patch(ax, g.difference(g.buffer(-s["beam"][0], join_style=2)), fc="#6b5638", ec="none", alpha=.9, zorder=z)
            for q in s["louvres"]["lines"]:
                ax.plot(q[::2], q[1::2], color="#8a7148", lw=.7, alpha=.55, zorder=z, solid_capstyle="butt")
        if s["kind"] == "pv":
            for t in np.linspace(g.bounds[1], g.bounds[3], s["modules"] + 1):
                ax.plot((g.bounds[0], g.bounds[2]), (t, t), color="#fff", lw=.4, zorder=z + .1)
    elif "r" in s and "c" in s:
        ax.add_patch(Circle(s["c"][:2], s["r"], fc=c, ec=INK, lw=.3, alpha=a, zorder=z))
        if s.get("trunk"):
            ax.add_patch(Circle(s["trunk"], .09, fc="#5a4632", ec="none", zorder=z + .1))
    elif s.get("path"):
        q = np.array(s["path"])[:, :2]
        if s["kind"] == "festoon":
            ax.plot(*q.T, color="#4a4a4a", lw=.35, zorder=9)
            ax.plot(*q.T, ls="none", marker="o", ms=1.2, mfc="#f2b53c", mec="none", zorder=9.1)
        else:
            w = s.get("w") or (s["size"][0] if s.get("size") else 0)
            q = [tuple(p) for i, p in enumerate(q) if not i or math.dist(p, q[i - 1]) > .01]
            poly_patch(ax, LineString(q).buffer(max(w, .03) / 2, cap_style=2, join_style=2), fc=c, ec="none", alpha=a, zorder=z)
    elif s.get("line"):
        ax.plot(*np.array(s["line"])[:, :2].T, color=c, lw=1.6 if s["kind"] != "light_line" else .5, alpha=a, zorder=z)
    elif s.get("c"):
        ax.plot(*s["c"][:2], marker="s", ms=1.6, color=c, zorder=7)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="draw a level")
    ap.add_argument("level")
    ap.add_argument("out")
    ap.add_argument("region", nargs="*", type=float)
    ap.add_argument("--ppm", type=float, default=40)
    ap.add_argument("--ids", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    draw(a.level, a.out, a.region or None, a.ppm, a.ids, a.check)
