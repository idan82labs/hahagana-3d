#!/usr/bin/env python3
"""options_draw - plans of the office options as pictures (cv2, fast).

    python3 options_draw.py L04 out.png [--layout open,exec] [--office 01,07] [--ppm 55]"""
import json, math, sys

import cv2
import numpy as np
from shapely.geometry import Polygon

import options_lib as L
from options_lib import CAT, V2, corners, extent, left, parts, place_boxes, pose, pt, rad

COL = {"work": (222, 184, 135), "meet": (150, 190, 230), "service": (170, 215, 200), "clinic": (240, 170, 190), "plant": (110, 175, 95), "decor": (200, 170, 220), "lobby": (225, 205, 150), "outdoor": (205, 190, 160)}
OWN = {"chair_task": (110, 130, 160), "chair_meeting": (110, 130, 160), "chair_visitor": (140, 150, 175), "cafe_chair": (140, 130, 120), "bar_stool": (140, 130, 120), "pc_monitor": (60, 60, 70), "pc_monitor_b": (60, 60, 70), "pc_dual": (60, 60, 70), "laptop": (90, 90, 100),
       "rug_rect": (236, 224, 236), "rug_round": (236, 224, 236), "sofa_2": (120, 160, 205), "sofa_3": (120, 160, 205), "sofa_corner": (120, 160, 205), "sofa_corner_r": (120, 160, 205), "armchair_lounge": (120, 160, 205), "phone_booth": (90, 120, 150),
       "acoustic_panel": (95, 140, 130), "acoustic_slats": (150, 110, 70), "tv_wall": (30, 30, 40), "whiteboard": (245, 245, 250), "desk_divider": (90, 140, 130)}
ZC = {"private": (255, 240, 214), "meeting": (222, 236, 252), "clinic": (253, 228, 235), "storage": (232, 232, 232), "kitchen": (222, 245, 236), "lounge": (240, 232, 248), "reception": (250, 243, 205), "open": (250, 250, 248)}


class Canvas:
    def __init__(s, x0, y0, x1, y1, ppm, title=""):
        s.x0, s.y1, s.k, s.h0 = x0, y1, ppm, 24 if title else 0
        s.im = np.full((int((y1 - y0) * ppm) + s.h0, int((x1 - x0) * ppm), 3), 255, np.uint8)
        if title:
            cv2.putText(s.im, title, (6, 17), cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 0, 0), 1, cv2.LINE_AA)

    def px(s, c):
        c = np.asarray(c, float).reshape(-1, 2)
        return np.round(np.stack([(c[:, 0] - s.x0) * s.k, (s.y1 - c[:, 1]) * s.k + s.h0], 1) * 16).astype(np.int32)

    def fill(s, c, col, line=None):
        p = s.px(c)
        if col is not None:
            cv2.fillPoly(s.im, [p], col[::-1], cv2.LINE_AA, 4)
        if line:
            cv2.polylines(s.im, [p], True, line[::-1], 1, cv2.LINE_AA, 4)

    def line(s, a, b, col, w=1):
        p = s.px([a, b])
        cv2.line(s.im, tuple(map(int, p[0])), tuple(map(int, p[1])), col[::-1], w, cv2.LINE_AA, 4)

    def text(s, p, t, col=(0, 0, 0), k=.35):
        q = s.px([p])[0] / 16
        cv2.putText(s.im, t, (int(q[0]), int(q[1])), cv2.FONT_HERSHEY_SIMPLEX, k, col[::-1], 1, cv2.LINE_AA)


def draw_items(c, items, faint=False):
    def key(e):
        x = extent(e["id"], e.get("wd"), e.get("s", 1))
        return (x[5] + e.get("z", 0) if x[2] < 1 else 3) + (e.get("z", 0) > 0) * .01
    for e in sorted(items, key=key):
        x0, y0, z0, x1, y1, z1 = extent(e["id"], e.get("wd"), e.get("s", 1))
        g = CAT[e["id"]].get("group") or "decor"
        col = OWN.get(e["id"], COL.get(g, (200, 200, 200)))
        P = pose(*e["p"], e.get("rot", 0))
        b = place_boxes(P, [(x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2, 1, 0, 0, 1])
        if g == "plant":
            q = c.px([b[:2]])[0]
            cv2.circle(c.im, tuple(map(int, q)), int((b[2] + b[3]) * .46 * c.k * 16), col[::-1], -1, cv2.LINE_AA, 4)
            cv2.circle(c.im, tuple(map(int, q)), int((b[2] + b[3]) * .46 * c.k * 16), (40, 90, 30), 1, cv2.LINE_AA, 4)
            continue
        k = corners(b)[0]
        if e["id"].startswith("sofa_corner"):          # L shape
            m = 1 if e["id"].endswith("_r") else -1
            q = np.array([(-x1 * m, y0), (x1 * m, y0), (x1 * m, y1), (x1 * m - .95 * m, y1), (x1 * m - .95 * m, y0 + .95), (-x1 * m, y0 + .95)])
            k = np.stack([P[0] + q[:, 0] * P[2] - q[:, 1] * P[3], P[1] + q[:, 0] * P[3] + q[:, 1] * P[2]], 1)
            c.fill(k, col, (70, 70, 70))
            continue
        c.fill(k, col, (70, 70, 70))
        if (y1 - y0) > .15 and e["id"] not in ("rug_rect", "rug_round", "bar_stool"):      # small stroke at the front
            v = V2(-P[3], P[2])
            f = b[:2] + v * b[3]
            c.line(f, f - v * min(.12, b[3]), (40, 40, 40))


def draw(o, L_, lay, path=None, ppm=50, title=None, margin=.6, extra=True, note=()):
    """picture of one layout ({walls, doors, items, zones}) of an office (options_lib.Office)"""
    x0, y0, x1, y1 = o.P.bounds
    c = Canvas(x0 - margin, y0 - margin, x1 + margin, y1 + margin, ppm, title or o.id)
    for w in L_["walls"]:
        if pt.full_height(w):
            c.fill(np.array(pt.wall_poly(w).exterior.coords), (150, 150, 150))
    c.fill(o.P.exterior.coords, ZC["open"])
    for h in o.P.interiors:
        c.fill(h.coords, (150, 150, 150))
    for z in (lay or {}).get("zones", []):
        if z["kind"] != "open":
            c.fill(z["poly"], ZC.get(z["kind"], (240, 240, 240)))
    for g in o.columns:
        c.fill(np.array(g.exterior.coords), (170, 90, 170))
    for b in o.fixtures:
        c.fill(corners(b)[0], (220, 60, 60))
    for e in o.edges:
        if e.kind == "glass":
            c.line(e.a, e.b, (40, 120, 230), 2)
            for a, _ in e.at:
                c.line(e.p(a, -.12), e.p(a, .10), (220, 40, 40), 1)
        elif e.kind == "punched":
            for a, b in e.win:
                c.line(e.p(max(a, 0)), e.p(min(b, e.L)), (40, 150, 255), 3)
    for d in o.doors:
        for b in d.swing:
            c.fill(corners(b)[0], None, (120, 190, 120))
        c.line(d.c - left(d.n) * d.w / 2, d.c + left(d.n) * d.w / 2, (0, 140, 0), 3)
    if lay:
        draw_items(c, lay.get("items", []))
        if extra:
            draw_items(c, lay.get("extras", []))
        W = {w.get("id", i): w for i, w in enumerate(lay["walls"])}
        for w in lay["walls"]:
            c.fill(np.array(pt.wall_poly(w).exterior.coords), (235, 120, 20) if w["kind"] == "partition" else (20, 170, 230))
        for d in lay["doors"]:
            for h, tip, op in pt.door_swing(d):
                r = math.dist(h, op)
                a0, a1 = math.atan2(tip[1] - h[1], tip[0] - h[0]), math.atan2(op[1] - h[1], op[0] - h[0])
                da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
                pts = [(h[0] + r * math.cos(a0 + da * t), h[1] + r * math.sin(a0 + da * t)) for t in np.linspace(0, 1, 9)]
                for a, b in zip(pts[:-1], pts[1:]):
                    c.line(a, b, (0, 150, 0))
                c.line(h, op, (0, 150, 0), 2)
    for p, col in note:
        q = c.px([p])[0]
        cv2.circle(c.im, tuple(map(int, q)), 60, col[::-1], -1, cv2.LINE_AA, 4)
    if path:
        cv2.imwrite(str(path), c.im)
    return c.im


def sheet(ims, cols, path, pad=8):
    """pictures in a grid"""
    rows = [ims[i:i + cols] for i in range(0, len(ims), cols)]
    out = []
    W = max(sum(i.shape[1] + pad for i in r) for r in rows)
    for r in rows:
        H = max(i.shape[0] for i in r)
        a = np.full((H + pad, W, 3), 255, np.uint8)
        x = 0
        for i in r:
            a[:i.shape[0], x:x + i.shape[1]] = i
            x += i.shape[1] + pad
        out.append(a)
    im = np.concatenate(out)
    cv2.imwrite(str(path), im)
    return im.shape


def main(a):
    opt = {k: a[a.index(k) + 1] for k in ("--layout", "--office", "--ppm", "--cols") if k in a}
    lv, out = a[0], a[1]
    O, P = L.load(lv)
    Y = json.loads((L.DATA / f"layouts/{lv}.json").read_text())
    ks = opt.get("--layout", "plan,open,exec,clinic,studio").split(",")
    no = opt.get("--office", "").split(",") if "--office" in opt else None
    ims = [draw(o, P, Y[o.id].get(k), ppm=float(opt.get("--ppm", 40)), title=f"{o.id} {k} {(Y[o.id].get(k) or {}).get('stats', '')}") for o in O if not no or o.id.split("-")[1] in no for k in ks]
    print(out, sheet(ims, int(opt.get("--cols", len(ks))), out))


if __name__ == "__main__":
    main(sys.argv[1:])
