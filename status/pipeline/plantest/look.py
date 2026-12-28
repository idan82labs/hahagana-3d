#!/usr/bin/env python3
"""Draws a plan file (status-plan/1), for looking at it.

    python3 status/pipeline/plantest/look.py PLAN.json OUT.png [--ppm 45] [--box x0 y0 x1 y1] [--ids] [--no-text]
"""
import json, math, sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

WALL = dict(core=(70, 70, 75), mamad=(150, 60, 140), demising=(35, 60, 190), partition=(40, 140, 220), partition_glass=(0, 170, 170), wc=(30, 130, 60), ext_solid=(120, 70, 30), parapet=(130, 150, 170), shaft=(120, 120, 120))
ROOM = dict(office=(255, 232, 200), corridor=(225, 240, 252), lobby=(205, 230, 250), mamad=(238, 215, 238), wc_m=(214, 240, 214), wc_f=(214, 240, 214), wc_acc=(214, 240, 214), stairs=(222, 222, 250), shaft=(215, 215, 215), balcony_shared=(212, 238, 228), balcony_assigned=(212, 238, 228),
            terrace=(212, 238, 228), utility=(238, 230, 214), retail=(255, 222, 222), management=(250, 240, 205), meeting=(250, 240, 205))
FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"


def rtl(s):
    """logical -> visual order for a line of Hebrew with numbers, enough for labels"""
    import re
    if not re.search("[\u0590-\u05ff]", s): return s
    return "".join(t if re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z.,:/]*", t) else t[::-1] for t in reversed(re.findall(r"[0-9A-Za-z][0-9A-Za-z.,:/]*|[^0-9A-Za-z]+", s)))


def rect(a, b, t):
    a, b = np.array(a, float), np.array(b, float); u = (b - a) / max(1e-9, np.linalg.norm(b - a)); v = np.array((-u[1], u[0])) * t / 2
    return [a - v, b - v, b + v, a + v]


class Sheet:
    def __init__(s, box, ppm=45, ground=None):
        s.x0, s.y0, s.x1, s.y1 = box; s.ppm = ppm; s.im = ground if ground is not None else np.full((int((s.y1 - s.y0) * ppm) + 1, int((s.x1 - s.x0) * ppm) + 1, 3), 255, np.uint8); s.txt = []

    def q(s, c): return np.round((np.asarray(c, float).reshape(-1, 2) - (s.x0, s.y1)) * (s.ppm, -s.ppm) * 16).astype(np.int32)
    def fill(s, c, col, al=1.):
        if al >= 1: cv2.fillPoly(s.im, [s.q(p) for p in c], col, cv2.LINE_AA, 4); return
        o = s.im.copy(); cv2.fillPoly(o, [s.q(p) for p in c], col, cv2.LINE_AA, 4); s.im[:] = cv2.addWeighted(o, al, s.im, 1 - al, 0)
    def line(s, c, col, w=1, close=False): cv2.polylines(s.im, [s.q(c)], close, col, w, cv2.LINE_AA, 4)
    def circle(s, c, r, col, w=1): cv2.circle(s.im, tuple(int(v) for v in s.q(c)[0]), int(r * s.ppm * 16), col, w, cv2.LINE_AA, 4)
    def arc(s, h, a, b, col, w=1):
        """quarter circle around h from a to b"""
        h, a, b = (np.array(v, float) for v in (h, a, b)); s.line([h + (a - h) * math.cos(t) + (b - h) * math.sin(t) for t in np.linspace(0, math.pi / 2, 13)], col, w)
    def text(s, p, t, col=(0, 0, 0), k=12): s.txt.append((p, t, col, k))

    def save(s, f):
        im = Image.fromarray(s.im); d = ImageDraw.Draw(im); fonts = {}
        for p, t, col, k in s.txt: x, y = s.q(p)[0] / 16; d.text((x, y), rtl(str(t)), fill=col, font=fonts.setdefault(k, ImageFont.truetype(FONT, k)), anchor="mm")
        im.save(f); return im


def plan(s, P, ids=False, text=True, items=()):
    for r in P.get("rooms", []): s.fill([r["poly"]] + r.get("holes", []), ROOM.get(r["kind"], (240, 240, 240))); s.line(r["poly"], (190, 180, 170), 1, True)
    for h in (P.get("slab") or {}).get("holes", []): s.line(h, (150, 150, 0), 1, True)
    s.line((P.get("slab") or {}).get("outer") or P["outline"], (160, 190, 180), 1, True); s.line(P["outline"], (255, 80, 0), 1, True); s.line(P.get("inner") or P["outline"], (255, 190, 140), 1, True)
    for f in P.get("structures", []):
        if f.get("poly"): s.line(f["poly"], (120, 120, 160), 1, True)
        elif f.get("path") and len(f["path"][0]) == 2: s.line(f["path"], (120, 120, 160), 1)
        elif f.get("c") and f.get("r"): s.circle(f["c"], f["r"], (120, 120, 160))
    for w in P["walls"]: s.fill([rect(w["a"], w["b"], w["t"])], WALL.get(w["kind"], (0, 0, 0)))
    for q in P["solids"]: s.fill([q["poly"]], (30, 30, 30)) if "poly" in q else s.circle(q["c"], q["r"], (30, 30, 30), -1)
    for f in P.get("facade", []):
        a, b = np.array(f["a"], float), np.array(f["b"], float); u = (b - a) / np.linalg.norm(b - a); n = np.array((-u[1], u[0])); d = f.get("depth", .2); at = lambda x, y: a + u * x + n * y
        if f["kind"] != "punched": L = math.dist(a, b); s.fill([[at(0, d * .2), at(L, d * .2), at(L, d * .5), at(0, d * .5)]], (150, 205, 235))
        for m in f.get("stations", []): s.line([at(m, 0), at(m, d)], (200, 0, 0), 2)
        for w in f.get("windows", []): s.fill([[at(w["s0"], -.02), at(w["s1"], -.02), at(w["s1"], d + .02), at(w["s0"], d + .02)]], (150, 205, 235)); s.line([at(w["s0"], d * .5), at(w["s1"], d * .5)], (0, 90, 160), 1)
    W = {w["id"]: w for w in P["walls"]}
    for d in P["doors"] + [d for f in P.get("facade", []) for d in f.get("doors", [])]:
        w = W.get(d.get("wall")); run = next((f for f in P.get("facade", []) if d in f.get("doors", [])), None); a, b = (np.array(q, float) for q in ((run["a"], run["b"]) if run else (w["a"], w["b"]) if w else (d["c"], (d["c"][0] + 1, d["c"][1])))); u = (b - a) / np.linalg.norm(b - a); c = np.array(d["c"], float)
        s.fill([rect(c - u * d["w"] / 2, c + u * d["w"] / 2, (w or {}).get("t", .2) + .04)], (255, 255, 255)); col = (0, 130, 130) if d["kind"] == "elevator" else (200, 60, 0)
        for h, o in ((d.get("hinge"), d.get("open_to")), (d.get("hinge2"), d.get("open_to2"))):
            if h and o: s.line([h, o], col, 2); k = np.array(h, float); r = math.dist(h, o); v = c - k; v = u * np.sign(v @ u) * r; s.arc(h, k + v, o, col)
        if not d.get("hinge"): s.line([c - u * d["w"] / 2, c + u * d["w"] / 2], col, 3)
    for t in P.get("stairs", []):
        for f in t["flights"]:
            for q in f["treads"]: s.line(q, (90, 90, 160))
            m = [np.mean(q, 0) for q in f["treads"]]; s.line([m[0], m[-1]], (200, 0, 120)); s.circle(m[0], .06, (200, 0, 120), -1)
        s.line(t["landing"], (90, 90, 160), 1, True)
    for e in P.get("elevators", []): c = e["car"]; s.line(e["shaft"], (0, 120, 120), 1, True); s.line(c, (0, 120, 120), 1, True); s.line([c[0], c[2]], (0, 120, 120)); s.line([c[1], c[3]], (0, 120, 120)); s.line(e["door"], (220, 0, 0), 3)
    for i in list(P.get("fixtures", [])) + list(items):
        w, d = i.get("wd") or SIZE.get(i["id"], (.5, .5)); t = math.radians(i.get("rot", 0)); u, v = np.array((math.cos(t), math.sin(t))), np.array((-math.sin(t), math.cos(t))); p = np.array(i["p"], float)
        s.line([p - u * w / 2 - v * d / 2, p + u * w / 2 - v * d / 2, p + u * w / 2 + v * d / 2, p - u * w / 2 + v * d / 2], (0, 120, 60), 1, True); s.line([p + v * d / 2 - u * w * .2, p + v * d / 2 + u * w * .2], (220, 60, 60), 2)
    if text:
        for r in P.get("rooms", []):
            k = max(9, int(.26 * s.ppm)); p = np.array(r.get("label") or np.mean(r["poly"], 0), float)
            if r["kind"] in ("shaft",) or r.get("area_poly", 9) < 2.2: k = max(8, k * 2 // 3)
            s.text(p + (0, .20), r["name_he"], (120, 0, 60), k); s.text(p - (0, .12), r.get("name_en") or "", (60, 60, 60), max(8, k * 3 // 4)); s.text(p - (0, .42), f"{r['area_printed']} m2" if r.get("area_printed") else f"({r.get('area_poly')})", (60, 60, 60), max(8, k * 3 // 4))
            if ids: s.text(p - (0, .7), r["id"], (0, 0, 160), 9)
    if ids:
        for w in P["walls"]: s.text((np.array(w["a"]) + w["b"]) / 2, w["id"], (0, 0, 220), 9)
        for d in P["doors"]: s.text(d["c"], d["id"], (200, 0, 0), 9)


SIZE = dict(wc_pan=(.37, .56), basin_counter=(.8, .44), basin_acc=(.55, .45), urinal=(.35, .35), fire_cabinet=(.9, .25), mamad_filter=(.6, .45), fridge=(.6, .65), desk_bench=(1.6, .8), chair_task=(.64, .57), chair_meeting=(.56, .57), chair_visitor=(.54, .56), table_meeting=(2.8, 1.1), table_meeting_l=(4, 1.2), table_meeting_s=(2, 1),
            sofa_3=(2.32, .91), sofa_2=(1.72, .89), armchair_lounge=(.71, .72), table_round_120=(1.2, 1.2), cabinet_low=(1.2, .47), cabinet_tall=(1, .47), kitchen_counter=(2.4, .65), printer_mfp=(.6, .7), reception_desk=(3.4, .9), plant_ficus=(.8, .76), desk_exec=(1.6, .8), coffee_table_organic=(1.2, .7), lockers=(1.2, .47), cafe_table_sq=(.7, .7), cafe_chair=(.45, .52), cafe_counter=(4.5, .8), retail_shelf=(1.2, .45), lobby_desk=(4.2, 1.12), lobby_sofa=(2.62, 1.11), lobby_armchair=(1.08, .95), phone_booth=(1, 1.04), whiteboard=(1.8, .09), tv_wall=(1.65, .06))


def main():
    a = sys.argv[1:]; ppm, box, ids, text = 45, None, "--ids" in a, "--no-text" not in a; a = [q for q in a if q not in ("--ids", "--no-text")]
    if "--ppm" in a: i = a.index("--ppm"); ppm = float(a[i + 1]); del a[i:i + 2]
    if "--box" in a: i = a.index("--box"); box = [float(q) for q in a[i + 1:i + 5]]; del a[i:i + 5]
    P = json.loads(Path(a[0]).read_text()); c = np.array((P.get("slab") or {}).get("outer") or P["outline"], float); lay = Path(a[0]).parents[1] / "layouts" / Path(a[0]).name; items = []
    if lay.exists():
        for k, v in json.loads(lay.read_text()).items(): q = v.get("plan") or {}; items += q.get("items", []); P["walls"] = P["walls"] + q.get("walls", []); P["doors"] = P["doors"] + q.get("doors", [])
    s = Sheet(box or (*(c.min(0) - .8), *(c.max(0) + .8)), ppm); plan(s, P, ids, text, items); s.save(a[1])


if __name__ == "__main__": main()
