"""Draws collision worlds, routes and tour tracks over the plan. usage: plot.py in.json out.png
in.json: {"w":16,"h":10,"cols":1,"panels":[{"title","obs":[{"k","P"|"c","r"}],"polys":[{"P","fc","ec"}],"paths":[{"p":[[x,y,..]],"c","l","w"}],"dots":[{"p","c","l","s"}],"rays":[[x,y,az,len,c]],"box":[x0,y0,x1,y1],"xy":[xlabel,ylabel],"free":false}]}"""
import json, sys, math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Circle
J = json.load(open(sys.argv[1])); P = J["panels"]; C = J.get("cols", 1); R = math.ceil(len(P) / C)
COL = dict(wall="#3b4351", solid="#6b7280", glass="#5aa9e6", edge="#d08c3a", furn="#b9a27c", site="#7a9a5a")
fig, ax = plt.subplots(R, C, figsize=(J.get("w", 16), J.get("h", 10)), squeeze=False)
for i, a in enumerate(ax.flat):
    if i >= len(P): a.axis("off"); continue
    q = P[i]
    for o in q.get("polys", []): a.add_patch(Polygon(o["P"], closed=True, fc=o.get("fc", "none"), ec=o.get("ec", "#ccc"), lw=.6))
    for o in q.get("obs", []):
        c = COL.get(o["k"], "#999"); a.add_patch(Polygon(o["P"], closed=True, fc=c, ec="none") if "P" in o else Circle(o["c"], o["r"], fc=c, ec="none"))
    for o in q.get("paths", []):
        if o["p"]: a.plot([p[0] for p in o["p"]], [p[1] for p in o["p"]], "-", color=o.get("c", "#e11d48"), lw=o.get("w", 1.6), label=o.get("l"))
    for x, y, az, l, c in q.get("rays", []): a.annotate("", (x + math.cos(az) * l, y + math.sin(az) * l), (x, y), arrowprops=dict(arrowstyle="->", color=c, lw=.7))
    for o in q.get("dots", []):
        a.plot(*o["p"][:2], "o", color=o.get("c", "#111"), ms=o.get("s", 4))
        if o.get("l"): a.annotate(o["l"], o["p"][:2], fontsize=7, xytext=(3, 3), textcoords="offset points")
    if not q.get("free"): a.set_aspect("equal")
    if q.get("box"): a.set_xlim(q["box"][0], q["box"][2]); a.set_ylim(q["box"][1], q["box"][3])
    else: a.autoscale_view()
    if q.get("xy"): a.set_xlabel(q["xy"][0]); a.set_ylabel(q["xy"][1])
    a.set_title(q.get("title", ""), fontsize=9); a.grid(alpha=.25)
    if any(o.get("l") for o in q.get("paths", [])): a.legend(fontsize=7, loc="best")
fig.tight_layout(); fig.savefig(sys.argv[2], dpi=J.get("dpi", 90)); print(sys.argv[2])
