#!/usr/bin/env python3
"""Checks the shipped exterior sets: size, mip count, mean colour against `avg`, roughness level, normal balance, seams. usage: check.py [set ...]"""
import json, struct, sys
import numpy as np
from materials import M
from encode import ROOT, decode, srgb2lin
J = json.loads((ROOT / "data/materials.json").read_text()); sets = {}
for i, v in M.items(): sets.setdefault(v[0], []).append(i)
bad = 0; total = 0


def seam(a):
    """jump across the tile border relative to the usual jump between neighbours (about 1 = seamless)"""
    a = a.astype(np.float32); r = []
    for ax in (0, 1): d = np.abs(np.diff(a, axis=ax)).mean(axis=1 - ax).mean(-1); r.append(np.abs(np.take(a, 0, ax) - np.take(a, -1, ax)).mean() / max(np.percentile(d, 90), .3))
    return max(r)


for s in sys.argv[1:] or sorted(sets):
    d = ROOT / "assets/tex" / s; n = 0; px = {}
    for k in ("albedo", "normal", "arh"):
        b = (d / f"{k}.ktx2").read_bytes(); n += len(b); w, h, _, _, _, lv, sc = struct.unpack("<7I", b[20:48]); px[k] = decode(d / f"{k}.ktx2")
        if (w, h, lv) != (1024, 1024, 11): bad += 1; print("!!", s, k, w, h, lv)
    mean = srgb2lin(px["albedo"] / 255.).reshape(-1, 3).mean(0); g = px["arh"][..., 1].mean() / 255; nm = px["normal"].reshape(-1, 3).mean(0) / 127.5 - 1; sm = [seam(px[k]) for k in px]; total += n; msg = ""
    for i in sets[s]:
        col = srgb2lin(np.array([int(J[i]["color"][j:j + 2], 16) for j in (1, 3, 5)]) / 255.); e = np.abs(mean * col - J[i]["avg"]).max() / max(J[i]["avg"])
        if J[i]["set"] != s or e > .04: bad += 1; msg += f" !! {i}: avg off by {e:.1%}"
    if abs(nm[0]) > .02 or abs(nm[1]) > .02 or not .42 < g < .6: msg += f" ?? normal {nm.round(3)} rough {g:.2f}"
    print(f"{s:16s} {n / 1024:5.0f} kB  mean {mean.round(3)}  arh.g {g:.2f}  seam " + " ".join(f"{x:.1f}" for x in sm) + msg, flush=True)
print(f"{total / 1048576:.1f} MB, {bad} problems"); sys.exit(bad > 0)
