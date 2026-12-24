"""Build the service furniture group.  python3 status/pipeline/furniture/furniture_service_build.py [id,id,... | module | all] [--nocheck]
      ... --custom door_office w=1.02 h=2.10 t=0.18 hand=r out=/path/name.glb      ... --plan L06 (or a plan json) > doors.json
Writes assets/furniture/<id>.glb (LOD0..2) and data/furniture.d/furniture_service.json (measured size, lods, slots, placement data)."""
import importlib, json, os, re, sys, time
from furniture_service_kit import *

MODULES = ["furniture_service_doors", "furniture_service_lights", "furniture_service_wc", "furniture_service_kitchen", "furniture_service_shelter", "furniture_service_access", "furniture_service_signs"]
OUT = ROOT / f"data/furniture.d/{TEAM}.json"
DOC = json.loads((ROOT / f"pipeline/furniture/{TEAM}_doc.json").read_text()) if (ROOT / f"pipeline/furniture/{TEAM}_doc.json").exists() else {}


SEED = json.loads((ROOT / "data/furniture_catalog.json").read_text())
NAMES = {   # extra assets (seed ids keep the names of the seed catalogue)
    "elevator_call": ("Lift call panel", "פאנל הזמנת מעלית"), "door_entry": ("Office entrance door", "דלת כניסה למשרד"), "door_shaft": ("Service shaft doors", "דלתות ארון שירות"), "exit_sign": ("Exit sign", "שלט יציאה"),
    "lamp_linear_common": ("Linear light", "גוף תאורה ליניארי"), "lamp_linear_120": ("Batten light", "גוף תאורה 120"), "lamp_linear_sus": ("Suspended linear light", "גוף תאורה תלוי"), "lamp_panel_common": ("LED panel", "פאנל לד"), "lamp_panel_120": ("LED panel 120x30", "פאנל לד 120×30"),
    "lamp_downlight_office": ("Downlight", "ספוט שקוע"), "lamp_downlight_retail": ("Downlight, black", "ספוט שחור"), "lamp_pendant_dome_office": ("Dome pendant", "מנורת תלייה"), "lamp_track_retail": ("Track spots", "פס ספוטים"),
    "diffuser_slot": ("Slot diffuser", "מפזר קווי"), "smoke_detector": ("Smoke detector", "גלאי עשן"), "sprinkler": ("Sprinkler", "מתז כיבוי"), "cctv_dome": ("Dome camera", "מצלמת כיפה"),
    "urinal_divider": ("Urinal screen", "מחיצת משתנות"), "wc_partition_end": ("Cubicle end wall", "דופן סיום תא"), "towel_dispenser": ("Paper towel dispenser", "מתקן מגבות נייר"),
    "reception_desk_s": ("Compact reception desk", "דלפק קבלה קטן"), "kitchen_splash": ("Splash back", "חיפוי קיר מטבח"), "microwave": ("Microwave", "מיקרוגל"), "dish_rack": ("Dish rack", "מתקן ייבוש כלים"), "extinguisher": ("Fire extinguisher", "מטף כיבוי"),
}


def names(i, e):
    if "names" in e: e["name_en"], e["name_he"] = e.pop("names"); return
    if i in SEED: return
    b = i if i in NAMES else e.get("variant_of", i); n = NAMES.get(b) or (SEED.get(b, {}).get("name_en", b), SEED.get(b, {}).get("name_he", b)); e["name_en"], e["name_he"] = n


def registry():
    R = {}
    for m in MODULES:
        try: mod = importlib.import_module(m)
        except ModuleNotFoundError: continue
        for x in mod.ASSETS: R[x["id"]] = {**x, "module": m}
    return R


def check(a):
    """winding vs normals, closed shells pointing outwards, UV degeneracy, loose parts"""
    msg = []
    for L in range(3):
        P, N, I, U, o = [], [], [], [], 0; mats = []
        for mat, (p, n, u, i, x) in a.welded(L).items(): P.append(p); N.append(n); U.append(u); I.append(i + o); o += len(p); mats += [mat] * len(i)
        P, N, U, I = map(np.concatenate, (P, N, U, I)); mats = np.array(mats)
        if not np.isfinite(P).all() or not np.isfinite(N).all() or not np.isfinite(U).all(): msg.append(f"LOD{L} NaN")
        c = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]); ar = np.linalg.norm(c, axis=1) / 2; d = np.einsum("ij,ij->i", unit(c), unit(N[I].sum(1)))
        for m in set(mats[(d < .1) & (ar > 1e-8)]): msg.append(f"LOD{L} {int(((d < .1) & (ar > 1e-8) & (mats == m)).sum())} tris with normals against the winding in {m}")
        e1, e2 = U[I[:, 1]] - U[I[:, 0]], U[I[:, 2]] - U[I[:, 0]]; ua = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) / 2; bad = (ua < ar * .02) & (ar > 1e-7) & ~np.char.startswith(mats.astype(str), "glass")
        if bad.sum(): msg.append(f"LOD{L} {int(bad.sum())} degenerate-uv tris in {sorted(set(mats[bad]))}")
        # connected shells
        from scipy.sparse import coo_matrix; from scipy.sparse.csgraph import connected_components
        _, w = np.unique(np.round(P * 5e4), axis=0, return_inverse=True); w = w.reshape(-1); J = w[I]; n = w.max() + 1; g = coo_matrix((np.ones(len(J) * 2), (np.r_[J[:, 0], J[:, 1]], np.r_[J[:, 1], J[:, 2]])), (n, n)); k, lab = connected_components(g, directed=False); tl = lab[J[:, 0]]
        vol = np.einsum("ij,ij->i", P[I[:, 0]] - P.mean(0), np.cross(P[I[:, 1]] - P.mean(0), P[I[:, 2]] - P.mean(0))) / 6; E = np.concatenate([J[:, [0, 1]], J[:, [1, 2]], J[:, [2, 0]]]); el = np.tile(tl, 3)
        key = {}; ek = E[:, 0] * n + E[:, 1]; rk = E[:, 1] * n + E[:, 0]; open_ = ~np.isin(ek, rk); boxes = []
        for q in np.unique(tl):
            t = tl == q; V = P[I[t].reshape(-1)]; boxes.append((V.min(0), V.max(0), mats[t][0], int(t.sum())))
            if not open_[el == q].any() and vol[t].sum() < -1e-10: msg.append(f"LOD{L} inside-out shell {mats[t][0]} at {np.round(V.mean(0), 3).tolist()}")
        if L == 0 and len(boxes) > 1:
            lo = np.array([b[0] for b in boxes]) - .0012; hi = np.array([b[1] for b in boxes]) + .0012; t = np.all((lo[:, None] <= hi[None]) & (lo[None] <= hi[:, None]), -1); k, lab = connected_components(coo_matrix(t), directed=False)
            if k > 1:
                big = np.bincount(lab, weights=[b[3] for b in boxes]).argmax()
                for q in range(k):
                    if q != big: i = np.flatnonzero(lab == q)[0]; msg.append(f"loose part: {boxes[i][2]} around {np.round((boxes[i][0] + boxes[i][1]) / 2, 3).tolist()}")
    return msg


def custom(arg):
    """exact-fit version for other teams: --custom door_office w=1.02 h=2.10 t=0.18 hand=r out=/path/name.glb"""
    R = registry(); x = R[arg[0]]; k = dict(q.split("=", 1) for q in arg[1:]); out = k.pop("out"); fn = R.get(arg[0] + "_r", x)["fn"] if k.pop("hand", "l") == "r" else x["fn"]
    a = build(arg[0], fn, **{**x.get("kw", {}), **{q: v if q == "sign" else float(v) for q, v in k.items()}}); a.save(out); print(out, [a.tris(L) for L in range(3)], a.bbox())


def level(q):
    """merged floor: path of a json file, or a level id such as L06 (common core + differences + own file)"""
    if Path(q).exists(): return json.loads(Path(q).read_text())
    sys.path.insert(0, str(ROOT / "pipeline/plan")); import plantools; return plantools.load_level(q)


def plan(q):
    """asset, position and rotation for every door of a floor: --plan L06 (or a json file) > doors.json
    p = opening centre on the wall centre line, rot = degrees (three: rotation.y), fit = exact | custom (then "make" holds the --custom arguments)"""
    from shapely.geometry import Point, Polygon
    P = level(q); W = {w["id"]: w for w in P["walls"]}; R = registry(); out = []; lifts = {e["id"]: np.mean(e["shaft"], 0) for e in P.get("elevators", [])}
    rooms = [(r, Polygon(r["poly"])) for r in P["rooms"] if r.get("poly")]; hose = {f.get("room") for f in P.get("fixtures", []) if f["id"] == "fire_cabinet"}
    for d in P["doors"]:
        w = W.get(d.get("wall")); k, c = d["kind"], np.array(d["c"], float)
        if d.get("leaf") == "cubicle" or not w: continue
        base = dict(elevator="elevator_door", shelter="door_shelter", wc="door_office", glass="door_glass", sliding="door_glass").get(k) or ("door_double" if d["h"] > 2.2 or d["w"] > 1.25 else "door_shaft") if k != "single" else "door_steel" if re.search("stair|shelter|util|liftlobby", d["id"]) else "door_entry"
        u = unit(np.subtract(w["b"], w["a"]).astype(float)); n = np.array([-u[1], u[0]]); to = c * 2 - lifts[d["lift"]] if d.get("lift") in lifts else d.get("open_to") or d.get("hinge") or (c + n); n = n if (np.asarray(to) - c) @ n >= 0 else -n
        rot = round(float(np.degrees(np.arctan2(n[1], n[0]))) - 90, 2) % 360; x = np.array([n[1], -n[0]]); r = bool(d.get("hinge") and R[base].get("hinge") and (np.array(d["hinge"]) - c) @ x > 0)
        inside = next((r_ for r_, g in rooms if r_["kind"] == "utility" and g.covers(Point(c - n * (w["t"] / 2 + .12)))), {}); he = inside.get("name_he") or ""
        sign = None if base != "door_shaft" else "f" if "כיבוי" in he or inside.get("id") in hose else "e" if "חשמל" in he else None
        fit = [e for i, e in R.items() if (i == base or i.startswith(base + "_")) and i.endswith("_r") == r and "opening" in e and abs(e["opening"][1] - d["h"]) < .03 and -.0155 < e["opening"][0] - d["w"] < .0355 and e["wall_fit"][0] - .004 <= w["t"] <= e["wall_fit"][1] + .004]
        q = min(fit, key=lambda e: (e.get("sign") != sign) * .001 + abs(e["opening"][0] - d["w"]) + abs(e["wall"] - w["t"]) + (.5 if e.get("sign") not in (None, sign) else 0), default=None)
        o = dict(door=d["id"], id=q["id"] if q else base, p=[round(float(v), 3) for v in c], rot=rot, fit="exact" if q else "custom"); q or o.update(make=[base, f"w={d['w']}", f"h={d['h']}", f"t={w['t']}", f"hand={'r' if r else 'l'}"]); out.append(o)
    print(json.dumps(out, indent=0)); print(len(out), "doors,", sum(o["fit"] == "exact" for o in out), "with a ready asset", file=sys.stderr)


def main():
    if "--custom" in sys.argv: return custom(sys.argv[sys.argv.index("--custom") + 1:])
    if "--plan" in sys.argv: return plan(sys.argv[sys.argv.index("--plan") + 1])
    arg = [x for x in sys.argv[1:] if not x.startswith("--")]; R = registry(); want = [q for x in arg for q in x.split(",") if q] or ["all"]; groups = {x["module"].removeprefix("furniture_service_") for x in R.values()}
    if bad := [q for q in want if q != "all" and q not in R and q not in groups]: sys.exit("unknown id or group: " + ", ".join(bad))
    ids = [i for i, x in R.items() if "all" in want or i in want or x["module"].removeprefix("furniture_service_") in want]; M = materials(); D = json.loads(OUT.read_text()) if OUT.exists() else {}
    own = {k for k in json.loads((ROOT / f"data/materials.d/{TEAM}.json").read_text()) if k[0] != "_"}      # the merge keeps the first definition of an id: never hide one of another team
    if clash := [f"{k} ({f.name})" for f in sorted((ROOT / "data/materials.d").glob("*.json")) if f.stem != TEAM for k in sorted(own & set(re.findall(r'"(\w+)"\s*:\s*{', f.read_text())))]: sys.exit("material ids already in use, choose other names: " + ", ".join(clash))
    for i in ids:
        x = R[i]; t0 = time.time(); a = build(i, x["fn"], **x.get("kw", {})); path = a.save(); lo, hi = a.bbox(); used = sorted({m for b in a.buf for m in b}); tr = [a.tris(L) for L in range(3)]
        slots = sorted({M[m]["slot"] for m in used if M.get(m, {}).get("slot")}); r3 = lambda v: [round(float(q), 3) for q in v]
        e = {k: v for k, v in x.items() if k not in ("id", "fn", "kw", "module")}; names(i, e); e.setdefault("group", "service"); e["glb"] = f"assets/furniture/{i}.glb"; e.setdefault("size", r3(hi - lo)); e["bbox"] = [r3(lo), r3(hi)]; e.update(leaf_y=[round(float(q), 4) for q in (lambda y: (y.min(), y.max()))(a.welded(0)["door_wood"][0][:, 1])]) if "opening" in e and "door_wood" in used else None; e.get("mount") == "wall" and "opening" not in e and e.setdefault("wall_y", 0 if lo[1] > -.002 else round(-e["size"][1] / 2, 4)); sl = e.get("slice"); sl and sl[0] and e.update(border=round(float(max(-lo[0], hi[0])) - sl[0], 3)); e["lods"] = tr; e["slots"] = slots; e["materials"] = used; e.setdefault("stretch", None); D[i] = e
        miss = [m for m in used if m not in M]; print(f"{i:28s} tris {tr}  {path.stat().st_size / 1024:5.0f} kB  bbox {r3(lo)} {r3(hi)}  {time.time() - t0:.1f}s", ("MISSING " + ",".join(miss)) if miss else "")
        if "--nocheck" not in sys.argv:
            for q in check(a)[:12]: print("    !", q)
    order = list(R); D = {k: D[k] for k in sorted((k for k in D if not k.startswith("_") and k in R), key=order.index)}; tmp = OUT.with_suffix(".tmp"); body = ",\n".join(f'{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}' for k, v in {**({"_doc": DOC} if DOC else {}), **D}.items()); tmp.write_text("{\n" + body + "\n}\n"); os.replace(tmp, OUT)


if __name__ == "__main__": main()
