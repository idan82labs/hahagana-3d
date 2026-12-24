#!/usr/bin/env python3
"""options - the layouts of the option picker (open, exec, clinic, studio, shell) for every office of L01-L06, and the medical centre of L01.

    python3 options.py [L04 ...] [--office 01,07] [--layout open,exec] [--tries 8] [--jobs 3] [--seed 0]

Reads data/plan/Lxx.json (walls, facades, offices, doors, water) and the drawn layout "plan" (only for its water connections); no coordinates in here.
Every office x layout is composed several times (options_plan.py, seeded), judged (score), checked for collisions with the real models (options_check.py)
and the best one without a hard collision is written to data/layouts.d/Lxx_<layout>.json; options_merge.py puts it into data/layouts/Lxx.json."""
import json, os, sys, time, traceback
from multiprocessing import get_context

import numpy as np
from shapely.geometry import Polygon

import options_check as C
import options_lib as L
import options_merge as M
import options_plan as P
import options_rooms as R
from options_dress import desks

LEVELS = ["L04", "L02", "L03", "L05", "L06", "L01"]
KINDS = ["open", "exec", "clinic", "studio", "shell"]


def rnd(p, n=3):
    return [round(float(x), n) + 0. for x in p]


def item(e):
    q = {"id": e["id"], "p": rnd(e["p"]), "rot": round(float(e.get("rot", 0) + 180) % 360 - 180, 1) + 0.}
    for k in ("wd", "sink"):
        if e.get(k) is not None:
            q[k] = rnd(e[k])
    for k in ("z", "s"):
        if e.get(k):
            q[k] = round(float(e[k]), 3)
    if e.get("v") is not None:
        q["v"] = e["v"]
    return q


def export(o, kind, W, D, items, zones, area=None):
    """layout in the form of CONTRACT 3.3 with running ids"""
    pre = f"{o.id}-{kind}"
    walls = [{"id": f"{pre}-w{i + 1:02d}", "kind": w["kind"], "a": rnd(w["a"], 4), "b": rnd(w["b"], 4), "t": w["t"], "office": o.id} for i, w in enumerate(W)]
    doors = []
    for i, d in enumerate(D):
        doors.append({"id": f"{pre}-d{i + 1:02d}", "kind": d["kind"], "wall": walls[d["wall"]]["id"], "c": rnd(d["c"], 4), "w": round(d["w"], 3), "h": d["h"], "hinge": rnd(d["hinge"], 4), "open_to": rnd(d["open_to"], 4),
                      **({k: rnd(d[k], 4) for k in ("hinge2", "open_to2")} if "hinge2" in d else {})})
    out = [item(e) for e in desks(items, 0, kind)]
    z = [{"kind": k, "poly": [rnd(p) for p in q], "area": round(Polygon(q).area, 1)} for k, q in zones]
    return {"walls": walls, "doors": doors, "items": out, "zones": z, "stats": P.numbers(out, zones, area or o.area)}


def shell(o):
    """bare floor: nothing but the outline"""
    z = [("open", list(o.P.exterior.coords)[:-1])]
    q = export(o, "shell", [], [], [], z)
    if any(k in ("sink", "own") for k in getattr(o, "water_kind", ())):
        q["capped"] = True
    return q


def one(job):
    """best layout for one office"""
    v, no, kind, tries, seed = job
    t = time.process_time()
    try:
        o, LV, sh = _office(v, no)
        if kind == "shell":
            return job, shell(o), (0, [], 1, 0, time.process_time() - t)
        cand, fails = [], 0
        for k in range(tries):
            rng = np.random.default_rng([seed, k, int(o.raw["index"]), (KINDS + ["plan"]).index(kind)])
            try:
                lay = P.PLANS[kind](o, rng, k)
                s = P.score(o, kind, lay)
            except Exception:
                traceback.print_exc()
                lay, s = None, P.INF
            if s >= P.INF:
                fails += 1
                continue
            cand.append((s, k, lay))
        cand.sort(key=lambda c: c[0])
        best = None
        for s, k, lay in cand[:4]:
            if best and s > best[0] + 1.5:
                break
            W, D, items, zones = P.finish(lay)
            q = export(o, kind, W, D, items, zones)
            rep = C.check(o, q, "own" if kind == "plan" else kind, shell=sh)
            hard = sum(r[0] in C.HARD for r in rep)
            s2 = s + 100 * hard + .25 * (len(rep) - hard)
            if best is None or s2 < best[0]:
                best = (s2, q, rep, k)
            if not rep:
                break
        C.save()
        if not best:
            return job, None, (P.INF, [("fail", "no layout found", 0)], fails, -1, time.process_time() - t)
        return job, best[1], (best[0], best[2], fails, best[3], time.process_time() - t)
    except Exception:
        return job, None, (P.INF, [("fail", traceback.format_exc(), 0)], tries, -1, time.process_time() - t)


_cache = {}


def _office(v, no):
    if v not in _cache:
        O, LV = L.load(v)
        _cache[v] = ({o.id: o for o in O}, LV, C.shell_of(LV))
    O, LV, sh = _cache[v]
    R.Layout.level = LV
    return O[no], LV, sh


def run(levels=("L04",), offices=None, kinds=KINDS, tries=8, jobs=3, seed=0, write=True, say=print):
    out = {}
    for v in levels:
        O, LV = L.load(v)
        _cache[v] = ({o.id: o for o in O}, LV, C.shell_of(LV))
        R.Layout.level = LV
        J = [(v, o.id, k, tries, seed) for k in kinds for o in sorted(O, key=lambda o: -o.area) if not offices or o.id.split("-")[1] in offices]
        ctx = get_context("fork")

        def save():
            for (v2, kind), Q in out.items():
                if v2 == v and Q:
                    f = M.SRC / f"{v}_{kind}.json"
                    old = json.loads(f.read_text()) if f.exists() else {}
                    old.update(Q)
                    ids = [o.id for o in O]
                    M.write(f, M.dumps({k: old[k] for k in ids if k in old}))
            M.merge(v)
        with ctx.Pool(min(jobs, len(J))) as pool:
            for n, (job, q, (s, rep, fails, k, sec)) in enumerate(pool.imap_unordered(one, J)):
                _, no, kind, _, _ = job
                hard = [r for r in rep if r[0] in C.HARD + ("fail",)]
                st = (q or {}).get("stats", {})
                say(f"{no} {kind:7s} score {s:6.1f} try {k} fails {fails} desks {st.get('desks')} rooms {st.get('rooms')} seats {st.get('seats')} treat {st.get('treat')} {st.get('density', '')} hard {len(hard)} soft {len(rep) - len(hard)} {sec:.1f}s", flush=True)
                for r in rep:
                    say("     ", *r, flush=True)
                if q and not hard:                      # nothing with a collision gets into the files
                    out.setdefault((v, kind), {})[no] = q
                if write and n % 4 == 3:
                    save()
        if write:
            save()
    return out


def main(a):
    opt = lambda k, d: a[a.index(k) + 1] if k in a else d
    lv = [x for x in a if x in LEVELS] or LEVELS
    of = opt("--office", "")
    run(lv, of.split(",") if of else None, opt("--layout", ",".join(KINDS)).split(","), int(opt("--tries", 8)), int(opt("--jobs", 3)), int(opt("--seed", 0)))


if __name__ == "__main__":
    main(sys.argv[1:])
