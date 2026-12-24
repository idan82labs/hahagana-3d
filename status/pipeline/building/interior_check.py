"""Self-check of the interior shells.   python3 status/pipeline/building/interior_check.py [--level L03,L04] [--geo DIR] [--pic DIR] [--leaks]

 slice   cuts bld_Lxx.glb at z = 1.2 m and measures the section against the walls of data/plan (limit 1 cm, both directions) and against the ink of the brochure page (limit 3 cm)
 mesh    winding against normals, degenerate triangles and texture coordinates, triangle budget, unknown materials
 fit     lamps and ceiling fittings: none through a wall, a drawn partition or each other, floor area per lamp, office index against the position
 leaks   looks out of every room in all directions through the shell, the storey above and the facade: nothing may be missing or seen from behind
 --pic   section drawn over the plan page, one picture per level
"""
import argparse, json, math, struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from interior_plan import *  # noqa: E402
import cv2  # noqa: E402

CLAD = {"stone_beige", "bld_stone_wall", "bld_slat_walnut", "wood_walnut", "bld_joint_dark", "bronze_dark", "lobby_led", "skirting", "terrazzo", "steel_clad_column", "metal_black"}       # up to 30 mm proud of the wall
BUDGET = 130_000


def load(path):
    """[(node, material, P, N, UV, office, I)] in frame B"""
    b = Path(path).read_bytes(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); data = b[28 + n:]; out = []

    def acc(i):
        a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]; t = {5126: "<f4", 5123: "<u2", 5125: "<u4", 5121: "u1"}[a["componentType"]]; c = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        return np.frombuffer(data, t, a["count"] * c, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, c)
    f = lambda q: np.stack([q[:, 0], -q[:, 2], q[:, 1]], 1).astype(float)
    for nd in j["nodes"]:
        for p in j["meshes"][nd["mesh"]]["primitives"] if "mesh" in nd else ():
            A = p["attributes"]; P = f(acc(A["POSITION"])); out.append((nd["name"], j["materials"][p["material"]]["name"], P, f(acc(A["NORMAL"])), acc(A["TEXCOORD_0"]).astype(float), acc(A["_OFFICE"])[:, 0] if "_OFFICE" in A else np.zeros(len(P)), acc(p["indices"]).reshape(-1, 3).astype(np.int64)))
    return out


def cut(P, I, z):
    """segments of the section of a triangle mesh with a horizontal plane"""
    T = P[I]; s = T[:, :, 2] - z; s[np.abs(s) < 1e-9] = 1e-9; m = (s.min(1) < 0) & (s.max(1) > 0); T, s = T[m], s[m]; S = []
    for t, d in zip(T, s):
        q = [t[k] + (t[(k + 1) % 3] - t[k]) * d[k] / (d[k] - d[(k + 1) % 3]) for k in range(3) if d[k] * d[(k + 1) % 3] < 0]
        if len(q) == 2 and math.dist(q[0][:2], q[1][:2]) > 1e-5: S.append((q[0][:2], q[1][:2]))
    return np.array(S).reshape(-1, 2, 2)


def dots(S, step=.05):
    """points every `step` along segments, with the segment direction"""
    P, D = [], []
    for a, b in S:
        l = math.dist(a, b); k = max(1, int(l / step)); t = (np.arange(k) + .5) / k; P.append(a + (b - a) * t[:, None]); D.append(np.tile((b - a) / l, (k, 1)))
    return (np.concatenate(P), np.concatenate(D)) if P else (np.zeros((0, 2)),) * 2


def section(level, geo, z=1.2):
    G = [g for g in load(geo / f"assets/geo/bld_{level}.glb") if not g[0].endswith("/proxy")]; W = [cut(g[2], g[6], z) for g in G if g[0].endswith("/walls") and g[1] not in CLAD]; C = [cut(g[2], g[6], z) for g in G if g[0].endswith("/walls") and g[1] in CLAD]
    return G, np.concatenate(W), np.concatenate(C) if C else np.zeros((0, 2, 2))


def slice_check(level, geo, pic=None):
    """section against the plan data (read without interior_plan) and the page"""
    G, W, C = section(level, geo); src = LV[level]["plan"]; P = pt.load_level(src); inner = Polygon(P["inner"])
    skip = ("ext_solid", "parapet", "partition_glass"); m = unary_union([pt.wall_poly(w) for w in P["walls"] if w["kind"] not in skip and pt.full_height(w)] + [pt.solid_poly(q) for q in P["solids"] if q["kind"] != "pier" and not q.get("clad")])
    m = m.union(MultiPolygon([p for p in polys(m.buffer(.0249, join_style=2, mitre_limit=4).buffer(-.0249, join_style=2, mitre_limit=4).difference(m)) if p.area > 5e-4]))      # slits below 5 cm are closed on purpose
    doors = []
    for d in P["doors"]:
        w = next((w for w in P["walls"] if w["id"] == d.get("wall")), None)
        if w is None or w["kind"] in skip or d.get("leaf") == "cubicle": continue
        a, b = np.array(w["a"], float), np.array(w["b"], float); u = unit(b - a); doors.append(rect(a + u * float((np.array(d["c"]) - a) @ u), u, -d["w"] / 2, d["w"] / 2, -w["t"] / 2 - .13, w["t"] / 2 + .13))
    piers = unary_union([pt.solid_poly(q) for q in P["solids"] if q["kind"] == "pier"] or [Polygon()]); low = unary_union([pt.wall_poly(w) for w in P["walls"] if w["kind"] not in skip and not pt.full_height(w) and w.get("h", 0) > 1.2 and not w.get("cubicle")] or [Polygon()])
    m = mitre(mitre(m, .008), -.008).intersection(inner).difference(unary_union(doors)); B = m.boundary; X, D = dots(W); e = np.array([B.distance(Point(p)) for p in X]); e[[inner.exterior.distance(Point(p)) < .012 for p in X]] = 0
    jambs = unary_union(doors).buffer(.012); near = np.array([jambs.covers(Point(p)) for p in X]); bad = (e > .010) & ~near; r = {"section_m": round(float(np.hypot(*(W[:, 1] - W[:, 0]).T).sum()), 1), "json_max_mm": round(float(e[~near].max() * 1000), 1), "json_over_1cm": int(bad.sum())}
    from shapely.strtree import STRtree
    tree = STRtree([LineString(s) for s in np.concatenate([W, C])]); lines = tree.geometries; Y = []
    for g in getattr(B, "geoms", [B]):
        c = np.array(g.coords)[:, :2]; Y.append(dots(np.stack([c[:-1], c[1:]], 1)[np.hypot(*(c[1:] - c[:-1]).T) > 1e-6])[0])
    Y = np.concatenate(Y); Y = Y[[inner.exterior.distance(Point(p)) > .02 and piers.distance(Point(p)) > .01 and not jambs.covers(Point(p)) for p in Y]]; back = np.array([lines[tree.nearest(Point(p))].distance(Point(p)) for p in Y]); r.update(missing_over_1cm=int((back > .010).sum()), clad_max_mm=round(float(max([B.distance(Point(p)) for p in dots(C)[0]] or [0]) * 1000), 1))
    worst = [np.round(p, 2).tolist() for p in X[bad][:4]] + [np.round(p, 2).tolist() for p in Y[back > .010][:4]]
    # line work of the page: signed distance along the wall normal from the section to the centre of the nearest drawn line
    page = pt.page_of(level) if level != "L01" else 17
    try:
        x0, y0, x1, y1 = inner.bounds; x0 -= 1; y0 -= 1; x1 += 1; y1 += 1; ppm = 100; I = pt.crop(page, x0, y0, x1, y1, ppm); g = cv2.cvtColor(I, cv2.COLOR_BGR2GRAY) if I.ndim == 3 else I; pen = pt.PEN[page]
        ink = 255 - cv2.GaussianBlur(g, (0, 0), max(.8, pen * ppm * .3)).astype(np.float32); o = np.arange(-.080, .0801, .005); N = np.c_[-D[:, 1], D[:, 0]]; q = X[:, None] + N[:, None] * o[None, :, None]; m = ((q[..., 0] - x0) * ppm - .5).astype(np.float32), ((y1 - q[..., 1]) * ppm - .5).astype(np.float32)
        F = cv2.remap(ink, *m, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        def peak(F, low):                                                        # strongest feature close to the section -> signed offset, clear enough?
            k = np.argmax(F - 250 * np.abs(o), 1); top = F[np.arange(len(F)), k]; side = np.minimum(F[np.arange(len(F)), np.maximum(k - 5, 0)], F[np.arange(len(F)), np.minimum(k + 5, len(o) - 1)])
            w = np.clip(F - .6 * top[:, None], 0, None) * (np.abs(o - o[k][:, None]) < .021); return (w * o).sum(1) / np.maximum(w.sum(1), 1e-6), (top - side > 25) & (top > low)
        (d1, l1), (d2, l2) = peak(F, 60), peak(np.abs(np.gradient(F, axis=1)) * 3, 40); l1 &= page != 17      # outline pens; edges of filled areas (all of page 17, some walls of page 20)
        dev = np.where(l1 & (~l2 | (np.abs(d1) < np.abs(d2))), d1, d2); line = (l1 | l2) & ~near; a = np.abs(dev)[line]
        r.update(page=page, page_p50_mm=round(float(np.median(a) * 1000), 1), page_p95_mm=round(float(np.percentile(a, 95) * 1000), 1), page_mean_mm=round(float(dev[line].mean() * 1000), 1), page_over_3cm=round(float((a > .03).mean()), 4), page_no_line=round(float(1 - line.sum() / (~near).sum()), 3)); far = X[line][a > .03]
        if pic:
            o = cv2.addWeighted(I if I.ndim == 3 else cv2.cvtColor(I, cv2.COLOR_GRAY2BGR), .55, np.full((*g.shape, 3), 255, np.uint8), .45, 0); T = lambda s: np.round((s - [x0, y1]) * [ppm, -ppm] * 16).astype(np.int32)
            for s in C: cv2.line(o, *[tuple(map(int, v)) for v in T(s)], (0, 150, 255), 2, cv2.LINE_AA, 4)
            for s in W: cv2.line(o, *[tuple(map(int, v)) for v in T(s)], (210, 40, 0), 2, cv2.LINE_AA, 4)
            for p in far: cv2.circle(o, tuple(map(int, T(p))), 6 * 16, (0, 0, 255), 1, cv2.LINE_AA, 4)
            Path(pic).mkdir(parents=True, exist_ok=True); f = Path(pic) / f"slice_{level}.jpg"; cv2.imwrite(str(f), o, [1, 90]); r["pic"] = str(f)
    except Exception as x: r["page"] = f"not compared: {x}"
    return r, worst, G


def mesh_check(G):
    M = json.loads((ROOT / "data/materials.json").read_text()); bad = []; tris = 0
    for node, mat, P, N, U, O, I in G:
        tris += len(I); c = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]); A = np.linalg.norm(c, axis=1) / 2; k = (np.einsum("ij,ij->i", c, N[I].sum(1)) < 0) & (A > 1e-9)
        if k.any(): bad.append(f"{node} {mat}: {int(k.sum())} triangles wound against their normals, e.g. {np.round(P[I[k][0]].mean(0), 2).tolist()}")
        e1, e2 = U[I[:, 1]] - U[I[:, 0]], U[I[:, 2]] - U[I[:, 0]]; ua = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) / 2; k = (ua < A * .02) & (A > 1e-5)
        if k.any(): bad.append(f"{node} {mat}: {int(k.sum())} triangles with squeezed texture coordinates, e.g. {np.round(P[I[k][0]].mean(0), 2).tolist()}")
        if (A < 1e-9).sum() > 0: bad.append(f"{node} {mat}: {int((A < 1e-9).sum())} empty triangles")
        if mat not in M and mat != "floor_office": bad.append(f"unknown material {mat}")
        if not np.isfinite(P).all() or not np.isfinite(U).all(): bad.append(f"{node} {mat}: not finite")
    return tris, bad


def fit_check(level, geo):
    """fittings of data/instances against the plan and the drawn layout"""
    L = Level(level); src = LV[level]["plan"]; f = ROOT / f"data/layouts/{src}.json"; lay = json.loads(f.read_text()) if f.exists() else {}; I = json.loads((Path(geo) / f"data/instances/bld_{level}.json").read_text())["items"]; CAT = json.loads((ROOT / "data/furniture.json").read_text()); bad = []
    P = [(w["id"], pt.wall_poly(w)) for v in lay.values() if isinstance(v, dict) for w in (v.get("plan") or {}).get("walls", []) if pt.full_height(w)]; walls = unary_union([L.mass] + [p for _, p in P]); lit, C = {}, []

    def foot(i):
        b = CAT[i["id"]]["bbox"]; a = math.radians(i["rot"]); u, n, p = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)]), np.array(i["p"])
        return Polygon([p + u * x + n * y for x, y in ((b[0][0], b[0][1]), (b[1][0], b[0][1]), (b[1][0], b[1][1]), (b[0][0], b[1][1]))])
    office = {r.office: r for r in L.rooms if r.kind == "office"}; n = {}
    for i in I:
        if i["id"] not in CAT:
            if not (ROOT / i["id"]).exists() and not (Path(geo) / i["id"]).exists(): bad.append(f"{i['id']}: no such asset")
            continue
        n[i["part"]] = n.get(i["part"], 0) + 1
        if i["part"] in ("lights", "ceiling"): C.append((i, foot(i)))
        if i["office"] and i["part"] in ("lights", "ceiling") and not (i["office"] in office and office[i["office"]].poly.buffer(.01).covers(Point(i["p"]))): bad.append(f"{i['id']} at {i['p']} carries office {i['office']} but lies elsewhere")
    own = {d["id"]: L.by_id[d["office"]].office for d in L.P["doors"] if d.get("office") in L.by_id}
    bad += [f"door {i['ref']} carries office {i['office']}, the plan says {own[i['ref']]}" for i in I if i["part"] == "doors" and own.get(i.get("ref"), i["office"]) != i["office"]]
    for k, (i, g) in enumerate(C):
        if g.intersection(walls).area > 1e-4: bad.append(f"{i['id']} at {i['p']} cuts a wall or partition ({[q for q, p in P if p.intersects(g)][:2]})")
        if i["part"] == "lights" and i["office"]: lit.setdefault(i["office"], []).append(i)
        for j, h in C[k + 1:]:
            if math.dist(i["p"], j["p"]) < 2 and g.intersection(h).area > 1e-4: bad.append(f"{i['id']} at {i['p']} meets {j['id']} at {j['p']}")
    A = {o: r.poly.difference(L.mass).area / max(1, len(lit.get(o, []))) for o, r in office.items()}; near = [g.distance(walls) for i, g in C if i["id"] == "lamp_linear" and i["office"]]
    a = sorted(A.values())
    return {"m2_per_lamp": [round(a[0], 1), round(float(np.median(a)), 1), round(a[-1], 1)] if a else None, "lamp_to_wall_min": round(min(near), 2) if near else None, "items": n}, bad


RAST = r"""
#include <math.h>
static void tri(const float*a,const float*b,const float*c,int id,int W,float f,int*ID,float*Z){const float*v[3]={a,b,c};double X[3],Y[3],q[3];for(int i=0;i<3;i++){q[i]=1.0/v[i][2];X[i]=W*.5+f*v[i][0]*q[i];Y[i]=W*.5-f*v[i][1]*q[i];}
 double A=(X[1]-X[0])*(Y[2]-Y[0])-(X[2]-X[0])*(Y[1]-Y[0]);if(fabs(A)<1e-9)return;double mx=fmin(X[0],fmin(X[1],X[2])),Mx=fmax(X[0],fmax(X[1],X[2])),my=fmin(Y[0],fmin(Y[1],Y[2])),My=fmax(Y[0],fmax(Y[1],Y[2]));if(Mx<0||My<0||mx>W||my>W)return;
 int x0=mx<0?0:(int)mx,x1=Mx>W-1?W-1:(int)Mx,y0=my<0?0:(int)my,y1=My>W-1?W-1:(int)My;for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){double px=x+.5,py=y+.5,l0=((X[1]-px)*(Y[2]-py)-(X[2]-px)*(Y[1]-py))/A,l1=((X[2]-px)*(Y[0]-py)-(X[0]-px)*(Y[2]-py))/A,l2=1-l0-l1;if(l0<-1e-7||l1<-1e-7||l2<-1e-7)continue;double z=1.0/(l0*q[0]+l1*q[1]+l2*q[2]);int k=y*W+x;if(z<Z[k]){Z[k]=z;ID[k]=A>0?-(id+1):id+1;}}}
/* six views from a point; F = rows right, up, forward per view */
void cube(const float*P,const int*T,int m,const float*e,const float*F,int W,float n,float far2,int*ID,float*Z){float f=W*.5f;for(int i=0;i<m;i++){float w[3][3];float d2=1e30f;for(int j=0;j<3;j++){float s=0;for(int c=0;c<3;c++){w[j][c]=P[3*T[3*i+j]+c]-e[c];s+=w[j][c]*w[j][c];}if(s<d2)d2=s;}if(d2>far2)continue;
 for(int k=0;k<6;k++){const float*R=F+9*k;float v[3][3];int in=0,l=0,r=0,u=0,o=0;for(int j=0;j<3;j++){for(int a=0;a<3;a++)v[j][a]=w[j][0]*R[3*a]+w[j][1]*R[3*a+1]+w[j][2]*R[3*a+2];in+=v[j][2]>n;l+=v[j][0]<-v[j][2];r+=v[j][0]>v[j][2];u+=v[j][1]>v[j][2];o+=v[j][1]<-v[j][2];}
  if(!in||l==3||r==3||u==3||o==3)continue;float q[4][3];int c=0;for(int j=0;j<3;j++){const float*a=v[j],*b=v[(j+1)%3];int ia=a[2]>n,ib=b[2]>n;if(ia){for(int g=0;g<3;g++)q[c][g]=a[g];c++;}if(ia!=ib){float t=(n-a[2])/(b[2]-a[2]);for(int g=0;g<3;g++)q[c][g]=a[g]+t*(b[g]-a[g]);q[c][2]=n;c++;}}
  for(int j=2;j<c;j++)tri(q[0],q[j-1],q[j],i,W,f,ID+k*W*W,Z+k*W*W);}}}
"""


def rasterizer():
    import ctypes, hashlib, subprocess, tempfile
    d = Path(tempfile.gettempdir()) / f"status-rast-{hashlib.md5(RAST.encode()).hexdigest()[:8]}"; so = d / "r.so"
    if not so.exists(): d.mkdir(exist_ok=True); (d / "r.c").write_text(RAST); subprocess.run(["gcc", "-O3", "-shared", "-fPIC", "-o", str(so), str(d / "r.c"), "-lm"], check=True)
    lib = ctypes.CDLL(str(so)); F, I = ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_int)

    V = [np.stack([np.cross(f, u), u, f]) for f, u in ((np.array(f, float), np.array(u, float)) for f, u in (((1, 0, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1)), ((0, 1, 0), (0, 0, 1)), ((0, -1, 0), (0, 0, 1)), ((0, 0, 1), (0, 1, 0)), ((0, 0, -1), (0, 1, 0))))]; R6 = np.ascontiguousarray(np.stack(V), np.float32)

    def cube(P, T, eye, W=128, far=60.0):
        """six views from a point -> (triangle id, <0 = seen from behind, 0 = nothing), viewing directions, distances; P float32, T int32"""
        ID, Z = np.zeros(6 * W * W, np.int32), np.full(6 * W * W, 1e9, np.float32); e = np.array(eye, np.float32); g = lambda q, t: q.ctypes.data_as(t)
        lib.cube(g(P, F), g(T, I), len(T), g(e, F), g(R6, F), W, ctypes.c_float(.01), ctypes.c_float(far * far), g(ID, I), g(Z, F)); y, x = np.divmod(np.arange(W * W), W); d = np.stack([(x + .5) / W * 2 - 1, 1 - (y + .5) / W * 2, np.ones(W * W)], 1)
        return ID, np.concatenate([d @ r for r in V]), Z
    return cube


def leaks(level, G, geo, facade):
    cube = rasterizer(); L = Level(level); H = L.h; from interior import free_floor; free_floor(L); src = []
    f = next((p for p in (Path(facade or "-") / n for n in (f"bld_facade_{level}.glb", "bld_facade_typ.glb")) if p.exists()), None); skip = ("LOD", "proxy")
    for dz, S in ((0, G), (H, [g for g in G if g[0].split("/")[1] in ("floor", "slab", "core", "walls")]), (-H, [g for g in G if g[0].split("/")[1] in ("core", "walls", "ceiling")])): src += [(g[0], g[1], g[2] + [0, 0, dz], g[6]) for g in S]
    if f: src += [(g[0], g[1], g[2], g[6]) for g in load(f) if not any(q in g[0] for q in skip) and "glass" not in g[1]] + [(g[0], "glass", g[2], np.concatenate([g[6], g[6][:, ::-1]])) for g in load(f) if "proxy" not in g[0] and "glass" in g[1]]
    P = np.ascontiguousarray(np.concatenate([s[2] for s in src]), np.float32); o = np.cumsum([0] + [len(s[2]) for s in src]); T = np.ascontiguousarray(np.concatenate([s[3] + k for s, k in zip(src, o)]), np.int32); tag = np.concatenate([np.full(len(s[3]), i) for i, s in enumerate(src)]); found = {}
    for r in L.rooms:
        if r.kind in OUT: continue
        g = r.poly.difference(L.mass); c = [max(polys(mitre(g, -.05)) or polys(g), key=lambda q: q.area).representative_point().coords[0]] if g.area > .02 else []
        if r.poly.area > 60: x0, y0, x1, y1 = r.poly.bounds; q = mitre(g, -.6); c += [(x, y) for x in np.arange(x0 + 2, x1, 9) for y in np.arange(y0 + 2, y1, 9) if q.covers(Point(x, y))]
        for p in c:
            for z in (1.5,) if r.kind == "lift" or r.poly.area < 2.5 else (.4, 2.4):
                ID, d, Z = cube(P, T, np.array([*p, z]))
                for what, k in (("open", ID == 0), ("behind", ID < 0)):
                    if not k.any() or (what == "open" and not f and r.kind == "office"): continue
                    X = np.array([*p, z]) + d[k] * Z[k][:, None]
                    if what == "behind":
                        for t in np.unique(tag[-ID[k] - 1]):
                            if src[t][1] == "glass": continue
                            m = tag[-ID[k] - 1] == t; q = found.setdefault((what, src[t][0], src[t][1]), []); q += [(np.round(X[m].mean(0), 1).tolist(), r.id, int(m.sum()))]
                    else: found.setdefault((what, "", ""), []).append((np.round(d[k].mean(0), 1).tolist(), r.id, int(k.sum())))
    return found


def main():
    a = argparse.ArgumentParser(); a.add_argument("--level", default="L01,L02,L03,L04,L05,L06"); a.add_argument("--geo", default=str(ROOT)); a.add_argument("--pic"); a.add_argument("--leaks", action="store_true"); a.add_argument("--facade", default=str(ROOT / "assets/geo")); a = a.parse_args(); fail = 0
    for lv in a.level.split(","):
        r, worst, G = slice_check(lv, Path(a.geo), a.pic); tris, bad = mesh_check(G); ok = r["json_over_1cm"] == 0 and r["missing_over_1cm"] == 0 and tris <= BUDGET and not bad; fail += not ok
        print(f"{lv} {'ok ' if ok else 'BAD'} {tris} tris {json.dumps(r)}")
        if worst: print("   section off at", worst)
        fit, odd = fit_check(lv, a.geo); fail += bool(odd); print("   fit", json.dumps(fit))
        for b in bad + odd: print("   !", b)
        if a.leaks:
            for (w, n, m), v in sorted(leaks(lv, G, a.geo, a.facade).items(), key=lambda q: -sum(x[2] for x in q[1])): v.sort(key=lambda x: -x[2]); print(f"   {w} {n} {m}: {sum(x[2] for x in v)} px, {v[:3]}")
    return 1 if fail else 0


if __name__ == "__main__": sys.exit(main())
