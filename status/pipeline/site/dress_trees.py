"""Trees and single shrubs of the survey (objects.json -> trees) nearer than tree_near as real models -> data/instances/site_trees.json; the far view draws all others."""
from collections import Counter

from dress_lib import *

P = lambda n: f"assets/plants/{n}.glb"
WANT = {                                                                                                     # species, form or taxon -> models that may stand for it
    "ficus": ("ficus_a", "ficus_b"), "olive": ("olive_a", "olive_b"), "carob": ("carob_a", "carob_b"), "eucalyptus": ("eucalyptus_a", "eucalyptus_b"), "jacaranda": ("jacaranda_a",), "street_young": ("street_young_a",), "pine": ("pine_aleppo_a",),
    "cypress": ("cypress_a", "cypress_b"), "broad_cone": ("broad_cypress_a", "broad_cypress_b"), "washingtonia": ("washingtonia_a", "washingtonia_b"), "date_palm": ("date_palm_a", "date_palm_b"),
    "Phoenix canariensis": ("canary_palm_a",), "Syagrus romanzoffiana": ("queen_palm_a",), "Schinus molle": ("olive_a",), "Acacia saligna / Pistacia thicket": ("carob_b", "olive_b")}
EXTRA = (("date_palm_a", 63.84, -52.41, 280, .8),)                                                          # not in the survey: on p. 9 of the brochure fronds of a palm hang into the left edge; model, place, turn, scale
SHOW = ("isl_E.1",)                                                                                          # bed before the entrance, planted by dress_scrub.py as in the architect's picture
DESIGN = dict(ficus_a=(7.2, 6.2), ficus_b=(6.2, 5.6), olive_a=(4.7, 4.8), olive_b=(4.0, 4.1), carob_a=(5.4, 7.4), carob_b=(4.3, 5.2), eucalyptus_a=(16.6, 8.2), eucalyptus_b=(13.8, 9.0), jacaranda_a=(8.0, 7.6), pine_aleppo_a=(10.8, 8.0), street_young_a=(3.6, 1.8),
              cypress_a=(10.6, 1.5), cypress_b=(8.8, 1.8), broad_cypress_a=(14.2, 5.0), broad_cypress_b=(12.0, 4.6), washingtonia_a=(12.4, 3.0), washingtonia_b=(8.2, 3.2), date_palm_a=(8.9, 6.0), date_palm_b=(7.1, 5.6), canary_palm_a=(5.2, 7.0), queen_palm_a=(7.6, 5.0))      # height, crown; agreed with the tree builder, used until the file exists
STAND = dict(ficus_b="ficus_a", olive_b="olive_a", carob_a="ficus_a", carob_b="ficus_a", eucalyptus_a="eucalyptus_b", jacaranda_a="ficus_a", street_young_a="ficus_a", washingtonia_b="washingtonia_a", date_palm_a="washingtonia_a", date_palm_b="washingtonia_a", canary_palm_a="washingtonia_a",
             queen_palm_a="washingtonia_a", broad_cypress_a="pine_aleppo_a", broad_cypress_b="pine_aleppo_a")                                                                                # stand-ins as long as a model is missing; a slim cypress has none: the agreed id stays in the list
PALM = ("washingtonia", "date_palm")
LOW, GAP = dict(broadleaf_a=1.2), .8                                                                         # perennial with leaves of 22 cm: largest scale (drawn larger it looks like a giant lettuce) and the metres between two of them
POSTS = Area([(e["asset"], Point(e["p"][:2])) for e in O["street"] if any(k in e["asset"] for k in ("lamp", "light", "signal", "sign_", "pole", "mast", "flag"))])


def dims(n):
    b = box_of(P(n)); return DESIGN.get(n, (5, 5)) if b is None else (b[1][2], (b[1][0] - b[0][0] + b[1][1] - b[0][1]) / 2 * .95)


def model(names, h, c, r, slim=1.0):
    """model and uniform scale that come closest to height h and crown c; slim = 0 (palms): to the height alone, so that no small model is blown up to a giant"""
    best = None
    for n in names:
        for m in ([n] if exists(P(n)) or not STAND.get(n) else [STAND[n]]):
            H, W = dims(m); bad = abs(math.log((h / H) / (c / W))) * slim + r.random() * .35 if slim else abs(math.log(h / H)) + r.random() * .12; s = (h / H) ** .62 * (c / W) ** .38 if slim else h / H
            if best is None or bad < best[0]: best = (bad, m, s, n)
    return best[1:]


def feet(x, y, q=.25): return min(top_z(x + a, y + b) for a in (-q, q) for b in (-q, q))


BUSH = dict(wild=("scrub_a", "scrub_a", "shrub_round_a", "silver_shrub_a"), garden=("shrub_round_a", "shrub_round_a", "broadleaf_a", "shrub_white_a"))


def bush(t, r, put):
    """a shrub of the survey: one plant if it is small, a clump of several if it is wide"""
    x, y = t["p"]; c, h = t["crown_d"], t["h"]; s = surface_at(x, y); wild = s is None or s["group"] in ("natural", "path"); kind = BUSH["wild" if wild else "garden"]
    n = 1 if c < 1.9 else int(min(7, max(2, round((c / 1.45) ** 2 * .8)))); main = kind[r.integers(len(kind))]
    for i in range(n):
        a = 2 * math.pi * (i + r.random() * .5) / max(1, n - (n > 3)); q = 0 if n == 1 or (n > 3 and i == n - 1) else (c / 2 - .55) * (.75 + .25 * r.random()); m = main if r.random() < .75 else kind[r.integers(len(kind))]; b = box_of(P(m)); w = (b[1][0] - b[0][0]); top = h * (1 if q == 0 else r.uniform(.68, .95))
        sc = float(np.clip(top / b[1][2] if n > 1 else (top / b[1][2]) ** .5 * (c / w) ** .5, .45, LOW.get(m, 2.1))); put(m, x + q * math.cos(a), y + q * math.sin(a), sc, r)


def build():
    out, rep, stand, moved, lost, low = [], Counter(), Counter(), 0, [], []
    hedge = Area([(i, LineString(h["path"])) for i, h in enumerate(O["hedges"])]); taken = [q["p"] for q in opt("data/instances/plaza_trees.json", {"items": []})["items"]]
    def ok(x, y, r=.45): p = Point(x, y); return not kerbless(x, y) and not ROAD.hit(p, r) and not HOUSE.hit(p, r) and not FENCES.hit(p, .3) and not OURS.contains(p)
    def plant(m, x, y, z, rot, s):
        k = in_view(P(m), x, y, z, rot, s)
        if k: rep[f"(in the way of the view {k})"] += 1
        else: out.append(item(P(m), x, y, z, rot, s)); rep[m] += 1
    def put(m, x, y, s, r):
        if m in LOW: q = free_spot(x, y, lambda a, b: ok(a, b, .55 * s) and not POSTS.hit(Point(a, b), .5 + .4 * s) and all(math.dist((a, b), c) >= GAP for c in low), 2.0); low.extend([q] if q else [])      # whole plant behind the kerb, never round a post
        else: q = free_spot(x, y, lambda a, b: ok(a, b, .3 * s), 1.0)
        if q and before_lens(*q): rep["(before a camera)"] += 1
        elif q: plant(m, *q, feet(*q, .2) - .02 * s, r.random() * 360, s)
    for t in O["trees"]:
        x, y = t["p"]
        if dist(x, y) >= NEAR: continue
        r = rng(x, y, "tree"); sp, tax = t["species"], t.get("taxon"); p = Point(x, y)
        if OURS.contains(p) or any(math.dist(q, t["p"]) < 2.2 for q in taken): rep["(ours)"] += 1; continue
        if sp == "shrub" and (surface_at(x, y) or {}).get("id") in SHOW: rep["(bed before the entrance)"] += 1; continue
        if sp == "shrub":
            if tax in ("Opuntia ficus-indica", "reeds", "Musa"):
                if tax == "reeds": [put("reeds_a", x + dx, y + dy, t["h"] / 2.78 * r.uniform(.85, 1.1), r) for dx, dy in r.normal(0, t["crown_d"] * .22, (max(2, int(t["crown_d"] ** 2 / 2.5)), 2))]
                else: rep["(" + tax + ")"] += 1; m = "broadleaf_a" if tax == "Musa" else "scrub_a"; [put(m, x + dx, y + dy, min(LOW.get(m, 2.2), t["h"] / .8), r) for dx, dy in r.normal(0, t["crown_d"] * .2, (3, 2))]
                continue
            if hedge.hit(p, 1.3): rep["(in a hedge)"] += 1; continue
            bush(t, r, put); continue
        q = free_spot(x, y, ok, 3.0)
        if q is None: lost.append((sp, t["p"])); continue
        moved += math.dist(q, t["p"]) > .3; names = WANT.get(tax) or WANT.get(t.get("form")) or WANT[sp]; m, s, want = model(names, t["h"], t["crown_d"], r, 0 if sp in PALM else .6 if sp == "cypress" else 1)
        if m != want: stand[want] += 1
        elif not exists(P(m)): stand[want + " (not there yet)"] += 1
        plant(m, *q, feet(*q) - .03, r.random() * 360, float(np.clip(s, .3, 1.75)))
    for m, x, y, rot, s in EXTRA:
        if ok(x, y) and exists(P(m)): plant(m, x, y, feet(x, y) - .03, rot, s)
        else: lost.append((m, [x, y]))
    write_list("site_trees", "Trees and shrubs within %d m of (35, 14)." % NEAR, out)
    return out, {"trees": len(out), "models": dict(rep), "stand-ins for": dict(stand), "moved off a road, wall or house": moved, "no room": lost}


if __name__ == "__main__": print(json.dumps(build()[1], ensure_ascii=False, indent=1))
