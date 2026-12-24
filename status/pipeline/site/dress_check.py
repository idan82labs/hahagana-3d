"""Does anything of the dressing lists stand in a lane, in a house or in the air?  Every foot is compared with ground.json and the ground model.  python3 pipeline/site/dress.py check"""
from dress_lib import *

ON_ROAD = ("manhole", "drain", "roundabout", "metronit", "sign_gantry")                                        # belong there
KEEP = 1.25                                                                                                  # m between a post and the middle of a lane


def build():
    rep = {}
    for n in ("site_trees", "site_street", "site_parked", "site_scrub"):
        L = opt(f"data/instances/{n}.json", {"items": []})["items"]; foot = {}; bad = dict(lane=[], house=[], floats=[], buried=[]); c = 0
        for q in L: k = (round(q["p"][0], 1), round(q["p"][1], 1)); foot[k] = min(foot.get(k, 9e9), q["z"])
        for q in L:
            x, y = q["p"]; m = q["id"].split("/")[-1][:-4]; b = box_of(q["id"])
            if b is None or q["z"] > foot[(round(x, 1), round(y, 1))] + .02 or (q.get("part") not in (None, "ped") and n == "site_street") or (b[0][2] > .5 and sum(o["p"] == q["p"] for o in L) > 1): continue                                     # hangs on something
            c += 1; s = q.get("s", 1); p = Point(x, y); a = math.radians(q.get("rot", 0)); w = [(x + (u * math.cos(a) - v * math.sin(a)) * s, y + (u * math.sin(a) + v * math.cos(a)) * s) for u in (b[0][0] * .8, b[1][0] * .8) for v in (b[0][1] * .8, b[1][1] * .8)]; note = [m, q["p"], None]
            wide = n in ("site_street", "site_parked") and b[1][2] * s < 4 and max(b[1][0] - b[0][0], b[1][1] - b[0][1]) * s > .8; pts = w if wide else [(x, y)]; zs = [top_z(*v) for v in pts] + [top_z(x, y)]; h = q["z"] + (b[0][2] * s if b[0][2] > 0 else 0)
            if not m.startswith(ON_ROAD) and n != "site_parked":
                i = LANE.hit(p, KEEP) if in_zone(x, y) or dist(x, y) < 160 else None
                if i and not (n == "site_scrub" and not ROAD.hit(p)): note[2] = i; bad["lane"].append(tuple(note))
            i = HOUSE.hit(p)
            if i and not (n == "site_street" and h - max(zs) > 2): bad["house"].append((m, q["p"], i))
            if in_zone(x, y, 1):
                if h - min(zs) > .22 + .35 * wide: bad["floats"].append((m, q["p"], round(h - min(zs), 2)))
                if h - max(zs) < -.45: bad["buried"].append((m, q["p"], round(h - max(zs), 2)))
        rep[n] = {"feet": c, **{k: [len(v)] + sorted(v, key=lambda e: math.dist(e[1], CENTRE))[:6] for k, v in bad.items() if v}}
    return None, rep


if __name__ == "__main__": print(json.dumps(build()[1], ensure_ascii=False, indent=1))
