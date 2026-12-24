#!/usr/bin/env python3
"""Self-check of the roof garden: python3 status/pipeline/building/roof_check.py [--root dir]

 mesh     winding against normals, empty triangles, squeezed texture coordinates, unknown materials, triangle budget
 look     looks around from many places on the deck, below the pergolas, in the rooms and from the air: nothing may be seen from behind
 fight    the same views: two faces closer than 1.5 mm to each other and parallel = z-fighting
 stand    every instance stands on a surface (deck, floor, soil) or hangs from a ceiling, within 20 mm
"""
import argparse, ctypes, hashlib, json, math, os, struct, subprocess, sys, tempfile
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; BUDGET = 180_000
RAST = r"""
#include <math.h>
typedef unsigned char u8; typedef struct {double x,y,z,u,v;} V;
static int W,H,aw; static const u8*AL; static int*ID,*I2; static float*Z,*Z2;
static void frag(int k,double z,int id){ if(z<Z[k]){Z2[k]=Z[k];I2[k]=ID[k];Z[k]=z;ID[k]=id;} else if(z<Z2[k]){Z2[k]=z;I2[k]=id;} }
static void tri(const V*a,const V*b,const V*c,int id,int al,int ortho,double f,double cx,double cy){
 const V*v[3]={a,b,c};double X[3],Y[3],q[3];for(int i=0;i<3;i++){q[i]=ortho?1.0:1.0/v[i]->z;X[i]=cx+f*v[i]->x*q[i];Y[i]=cy-f*v[i]->y*q[i];}
 double A=(X[1]-X[0])*(Y[2]-Y[0])-(X[2]-X[0])*(Y[1]-Y[0]);if(fabs(A)<1e-12)return;double iA=1/A;
 double mx=fmin(X[0],fmin(X[1],X[2])),Mx=fmax(X[0],fmax(X[1],X[2])),my=fmin(Y[0],fmin(Y[1],Y[2])),My=fmax(Y[0],fmax(Y[1],Y[2]));if(Mx<0||My<0||mx>W||my>H)return;
 int x0=mx<0?0:(int)ceil(mx-.5),x1=Mx>W-.5?W-1:(int)floor(Mx-.5),y0=my<0?0:(int)ceil(my-.5),y1=My>H-.5?H-1:(int)floor(My-.5);if(x0<0)x0=0;if(y0<0)y0=0;int s=A>0?-(id+1):id+1;
 for(int y=y0;y<=y1;y++){double py=y+.5;for(int x=x0;x<=x1;x++){double px=x+.5,l0=((X[1]-px)*(Y[2]-py)-(X[2]-px)*(Y[1]-py))*iA,l1=((X[2]-px)*(Y[0]-py)-(X[0]-px)*(Y[2]-py))*iA,l2=1-l0-l1;if(l0<-1e-9||l1<-1e-9||l2<-1e-9)continue;
  double z=ortho?l0*v[0]->z+l1*v[1]->z+l2*v[2]->z:1.0/(l0*q[0]+l1*q[1]+l2*q[2]);int k=y*W+x;if(z>=Z2[k])continue;
  if(al){double w=ortho?1:z,u=(l0*v[0]->u*q[0]+l1*v[1]->u*q[1]+l2*v[2]->u*q[2])*w,t=(l0*v[0]->v*q[0]+l1*v[1]->v*q[1]+l2*v[2]->v*q[2])*w;int iu=(int)(u*aw),iv=(int)(t*aw);if(iu<0)iu=0;if(iv<0)iv=0;if(iu>=aw)iu=aw-1;if(iv>=aw)iv=aw-1;if(AL[iv*aw+iu]<128)continue;}
  frag(k,z,s);}}}
void raster(const float*P,const float*UV,const int*T,const u8*AF,int m,const float*e,const float*R,double f,double cx,double cy,int w,int h,double n,int ortho,const u8*al,int aw_,int*id,float*z,int*id2,float*z2){
 W=w;H=h;AL=al;aw=aw_;ID=id;Z=z;I2=id2;Z2=z2;for(int i=0;i<m;i++){V v[3];int in=0;for(int j=0;j<3;j++){const float*p=P+3*T[3*i+j];double d[3]={p[0]-e[0],p[1]-e[1],p[2]-e[2]};v[j].x=d[0]*R[0]+d[1]*R[1]+d[2]*R[2];v[j].y=d[0]*R[3]+d[1]*R[4]+d[2]*R[5];v[j].z=d[0]*R[6]+d[1]*R[7]+d[2]*R[8];const float*t=UV+2*T[3*i+j];v[j].u=t[0];v[j].v=t[1];in+=v[j].z>n;}
  if(!in)continue;if(in==3){tri(v,v+1,v+2,i,AF[i],ortho,f,cx,cy);continue;}
  V q[4];int c=0;for(int j=0;j<3;j++){V*a=v+j,*b=v+(j+1)%3;int ia=a->z>n,ib=b->z>n;if(ia)q[c++]=*a;if(ia!=ib){double t=(n-a->z)/(b->z-a->z);V o={a->x+t*(b->x-a->x),a->y+t*(b->y-a->y),n,a->u+t*(b->u-a->u),a->v+t*(b->v-a->v)};q[c++]=o;}}
  for(int j=2;j<c;j++)tri(q,q+j-1,q+j,i,AF[i],ortho,f,cx,cy);}}
"""


def raster_lib():
    d = Path(os.environ.get("SCRATCH") or tempfile.gettempdir()) / f"status-roof-{hashlib.md5(RAST.encode()).hexdigest()[:8]}"; so = d / "r.so"
    if not so.exists(): d.mkdir(exist_ok=True); (d / "r.c").write_text(RAST); subprocess.run(["gcc", "-O3", "-ffast-math", "-shared", "-fPIC", "-o", str(so), str(d / "r.c"), "-lm"], check=True)
    return ctypes.CDLL(str(so))


def look_at(eye, at, up=(0, 0, 1)):
    f = np.subtract(at, eye).astype(float); f /= np.linalg.norm(f); u = np.array(up, float); u = np.array([0, 1.0, 0]) if abs(f @ u) > .999 else u; r = np.cross(f, u); r /= np.linalg.norm(r); return np.stack([r, np.cross(r, f), f])


def raster(M, eye, R, W, H, f, c=None, near=.03, ortho=False, alpha=None, lib=[None]):
    """first and second surface per pixel: ids (triangle + 1, negative = seen from behind, 0 = nothing) and depths along the view axis"""
    lib[0] = lib[0] or raster_lib(); cx, cy = c or (W / 2, H / 2); I, J = np.zeros(W * H, np.int32), np.zeros(W * H, np.int32); Z, Y = np.full(W * H, 1e9, np.float32), np.full(W * H, 1e9, np.float32); al = np.zeros((1, 1), np.uint8) if alpha is None else alpha; p = lambda q: q.ctypes.data_as(ctypes.c_void_p); D = ctypes.c_double; e, r = np.array(eye, np.float32), np.ascontiguousarray(R, np.float32)
    lib[0].raster(p(M["P"]), p(M["UV"]), p(M["T"]), p(M["AF"]), len(M["T"]), p(e), p(r), D(f), D(cx), D(cy), W, H, D(near), int(ortho), p(al), al.shape[1], p(I), p(Z), p(J), p(Y)); return I, Z, J, Y


TWO = ("glass", "leaf", "petal", "fol")          # two-sided materials
TY = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}; NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def load(path, lod=None):
    """[(node, material, P, N, UV, colour, I)] in frame B; quantised files allowed; lod = number of the LOD node to take, or the nearest coarser one that exists"""
    b = Path(path).read_bytes(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); data = b[28 + n:]; out = []

    def acc(i):
        a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]; t = np.dtype(TY[a["componentType"]]); c = NC[a["type"]]; st = v.get("byteStride") or t.itemsize * c; o = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        r = np.frombuffer(data, "u1", st * (a["count"] - 1) + t.itemsize * c, o); r = np.lib.stride_tricks.as_strided(r, (a["count"], t.itemsize * c), (st, 1)).copy().view(t).reshape(-1, c)
        return np.maximum(r / np.iinfo(t).max, -1) if a.get("normalized") else r
    yb = lambda q: np.stack([q[:, 0], -q[:, 2], q[:, 1]], 1).astype(np.float32); names = [q.get("name", "") for q in j["nodes"]]; take = None
    if lod is not None and any(q.startswith("LOD") for q in names): have = sorted(int(q[3]) for q in names if q.startswith("LOD")); take = f"LOD{min(have, key=lambda h: abs(h - lod))}"
    for nd in j["nodes"]:
        if "mesh" not in nd or (take and not nd.get("name", "").startswith(take)) or (nd.get("extras") or {}).get("rt") == "proxy": continue
        s, t = np.array(nd.get("scale", (1, 1, 1)), float), np.array(nd.get("translation", (0, 0, 0)), float)
        for p in j["meshes"][nd["mesh"]]["primitives"]:
            A = p["attributes"]; P = acc(A["POSITION"]) * s + t; C = acc(A["COLOR_0"]).astype(np.float32) if "COLOR_0" in A else np.ones((len(P), 4), np.float32)
            out.append((nd.get("name", ""), j["materials"][p["material"]]["name"], yb(P), yb(acc(A["NORMAL"])), acc(A["TEXCOORD_0"]).astype(np.float32) if "TEXCOORD_0" in A else np.zeros((len(P), 2), np.float32), C, acc(p["indices"]).reshape(-1, 3).astype(np.int32)))
    return out


def place(G, p, rot=0.0, s=1.0, wd=None, size=None):
    """transformed copy of a loaded asset; wd stretches the footprint: parts beyond a quarter of the size keep their shape and move outwards"""
    a = math.radians(rot); c, d = math.cos(a), math.sin(a); R = np.array([[c, d, 0], [-d, c, 0], [0, 0, 1]], np.float32); out = []
    for n, m, P, N, U, C, I in G:
        P = P.copy()
        for k in range(2):
            if wd and size and abs(wd[k] - size[k]) > 1e-3: e = (wd[k] - size[k]) / 2; q = size[k] / 4; P[:, k] += np.clip(P[:, k] / q, -1, 1) * e
        out.append((n, m, (P * s) @ R + np.array(p, np.float32), N @ R, U, C, I))
    return out


def merge(G, atlas=()):
    o = np.cumsum([0] + [len(g[2]) for g in G]); cat = lambda k: np.ascontiguousarray(np.concatenate([g[k] for g in G])); T = np.ascontiguousarray(np.concatenate([g[6] + b for g, b in zip(G, o)]), np.int32); cnt = [len(g[6]) for g in G]
    return {"P": cat(2).astype(np.float32), "N": cat(3).astype(np.float32), "UV": cat(4).astype(np.float32), "C": cat(5).astype(np.float32), "T": T, "tag": np.repeat(np.arange(len(G)), cnt), "AF": np.repeat(np.array([g[1] in atlas for g in G], np.uint8), cnt), "src": [(g[0], g[1]) for g in G]}


def mesh(G, table):
    bad = []; tris = 0
    for node, mat, P, N, U, C, I in G:
        tris += len(I); P = P.astype(float); c = np.cross(P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]); A = np.linalg.norm(c, axis=1) / 2; k = (np.einsum("ij,ij->i", c, N[I].sum(1)) < 0) & (A > 1e-8); at = lambda k: np.round(P[I[k][0]].mean(0), 2).tolist()
        if A[k].sum() > 1e-4 and not mat.startswith(TWO): bad.append(f"{node} {mat}: {int(k.sum())} triangles wound against their normals, e.g. {at(k)}")
        e1, e2 = U[I[:, 1]] - U[I[:, 0]], U[I[:, 2]] - U[I[:, 0]]; ua = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) / 2; k = (np.abs(ua / np.maximum(A, 1e-12) - 1) > .35) & (A > 1e-4) & (not mat.startswith(("glass", "bark")))          # bark goes a whole number of times round the stem: finer on thin ones
        if A[k].sum() > .5 and (table.get(mat) or {}).get("set"): bad.append(f"{node} {mat}: texture scale is off on {int(k.sum())} triangles ({A[k].sum():.2f} m2, factor {np.median(ua[k] / A[k]):.2f}), e.g. {at(k)}")
        a, b = P[I[:, 1]] - P[I[:, 0]], P[I[:, 2]] - P[I[:, 0]]; x = np.maximum(np.linalg.norm(a, axis=1), 1e-9); j0 = e1 / x[:, None]; j1 = (e2 - j0 * ((a * b).sum(1) / x)[:, None]) / np.maximum(2 * A / x, 1e-9)[:, None]; q = (j0 ** 2 + j1 ** 2).sum(1); w = np.sqrt(np.maximum(q * q - 16 * ua * ua / np.maximum(4 * A * A, 1e-18), 0)); thin = 2 * A / np.maximum(np.maximum(x, np.linalg.norm(b, axis=1)), np.linalg.norm(a - b, axis=1)) < .04; k = (np.sqrt((q + w) / np.maximum(q - w, 1e-12)) > (4.5 if mat.startswith("bark") else 1.6)) & (A > 1e-4) & (not mat.startswith("glass")) & (~thin | mat.startswith("bark"))          # not on chamfers; the thin ends of branches may stretch the bark
        if A[k].sum() > .5 and (table.get(mat) or {}).get("set"): bad.append(f"{node} {mat}: texture is stretched on {int(k.sum())} triangles ({A[k].sum():.2f} m2), e.g. {at(k)}")
        if (A < 1e-10).any(): bad.append(f"{node} {mat}: {int((A < 1e-10).sum())} empty triangles, e.g. {at(A < 1e-10)}")
        if mat not in table: bad.append(f"unknown material {mat}")
        if not (np.isfinite(P).all() and np.isfinite(U).all()): bad.append(f"{node} {mat}: not finite")
    return tris, bad


def rooms(P=[]):
    """a place in every room of the pavilions (the shafts are closed) and in the middle of every stretch of the walkways through the technical zone"""
    if not P:
        from roof import Roof
        R = Roof(); R.shapes(); P += [tuple(r.poly.representative_point().coords[0]) for b in R.blocks.values() for r in b.rooms if r.walls != "concrete_fair"]
        P += [tuple(np.add(a, b) / 2) for w in R.d["tech"]["walkway"] for a, b in zip(w[:-1], w[1:])]
    return P


def views(z0):
    """(eye, target, field of view): on the deck, under the pergolas, rooms, technical zone, air"""
    v = []
    for x, y in ((5, 8), (3, 22), (14, 6), (28, 5), (29, 13), (38, 6.2), (50, 4), (57, 5), (63, 6), (66, 12), (62, 17), (20, 5.2), (9, 16.6), (17, 16.5)):
        for a in range(0, 360, 90): v.append(((x, y, z0 + 1.6), (x + 5 * math.cos(math.radians(a + 7 * x)), y + 5 * math.sin(math.radians(a + 7 * x)), z0 + 1.6 + (1.6 if a % 180 else -1.6)), 88))
    for x, y in [(28, 20), (55, 20), (36, 25)] + rooms(): v += [((x, y, z0 + 1.7), (x + 5 * math.cos(a), y + 5 * math.sin(a), z0 + b), 85) for a, b in ((0, .4), (1.57, 2.6), (3.14, .6), (4.71, 2.6))]
    for x, y, h in ((-20, -30, 32), (30, -40, 22), (80, -30, 26), (95, 20, 24), (60, 55, 26), (20, 60, 30), (-25, 25, 22), (38, 8, 70)): v.append(((x, y, z0 + h), (36, 11, z0), 34))
    return v


def opening(M, eye, d, px, at, two, S={}):
    """width in metres of the opening through which the pixel in direction d sees a back face: exact rays, because the depths of the pictures are rounded and a front and a back face that
    meet at an outline can change places. px = width of a pixel at distance 1, at = distance of the back face"""
    if S.get("M") is not M: T = M["P"][M["T"]].astype(float); c = (T.min(1) + T.max(1)) / 2; S.update(M=M, T=T, c=c, r=np.linalg.norm(T - c[:, None], axis=2).max(1))
    l = np.linalg.norm(d); u = d / l; w = S["c"] - eye; t = w @ u; m = np.flatnonzero((t > -S["r"]) & (np.linalg.norm(w - t[:, None] * u, axis=1) < S["r"] + 1.5 * px * np.maximum(t, 0) + 1e-6)); A, B, C = S["T"][m].transpose(1, 0, 2); e, g = B - A, C - A; o = eye - A
    x = np.cross(u, (0, 0, 1.0)); x /= np.linalg.norm(x); y = np.cross(x, u); hit = []
    for i in range(25):
        q = u + ((i % 5 - 2) * x + (i // 5 - 2) * y) * px / l * .23; h = np.cross(q, g); D = np.einsum("ij,ij->i", e, h); D = np.where(np.abs(D) < 1e-18, 1e-18, D); a = np.einsum("ij,ij->i", o, h) / D; n = np.cross(o, e); b = n @ q / D; z = np.einsum("ij,ij->i", g, n) / D
        k = np.flatnonzero((a >= -1e-9) & (b >= -1e-9) & (a + b <= 1 + 1e-9) & (z * l > .03))
        if len(k): k = k[z[k] <= z[k].min() + 1e-7]; hit.append(bool((D[k] < 0).all() and not two[M["tag"][m[k]]].any()))          # D < 0: seen from behind
    return float(np.mean(hit)) * px * at if hit else 0.0


def look(M, z0, pix=300):
    """back faces and z-fighting seen from the views"""
    back, fight, total = {}, {}, 0; fn = np.cross(M["P"][M["T"][:, 1]] - M["P"][M["T"][:, 0]], M["P"][M["T"][:, 2]] - M["P"][M["T"][:, 0]]).astype(float); fn /= np.maximum(1e-12, np.linalg.norm(fn, axis=1))[:, None]; two = np.array([m.startswith(TWO) for _, m in M["src"]]); skipped = []
    for eye, at, fov in views(z0):
        R = look_at(eye, at); f = pix / 2 / math.tan(math.radians(fov) / 2); I, Z, J, Y = raster(M, eye, R, pix, pix, f); k = np.flatnonzero(I); t = np.abs(I[k]) - 1; total += len(k); y, x = np.divmod(k, pix); d = np.stack([(x + .5 - pix / 2) / f, (pix / 2 - y - .5) / f, np.ones(len(k))], 1) @ R; X = np.array(eye) + d * Z[k][:, None]
        b = (I[k] < 0) & ~two[M["tag"][t]]
        if len(k) and b.mean() > .4: skipped.append(tuple(np.round(eye, 1).tolist())); continue          # the eye is inside a solid
        for i in np.flatnonzero(b): b[i] = opening(M, np.array(eye, float), d[i], 1 / f, Z[k][i], two) > .0003
        for g in np.unique(M["tag"][t[b]]): m = b & (M["tag"][t] == g); back.setdefault(M["src"][g], []).append((int(m.sum()), np.round(X[m].mean(0), 2).tolist()))
        s = np.abs(J[k]) - 1; ok = (J[k] != 0) & (I[k] > 0) & (J[k] > 0); par = np.zeros(len(k), bool); par[ok] = np.einsum("ij,ij->i", fn[t[ok]], fn[s[ok]]) > .9995; cos = np.abs(np.einsum("ij,ij->i", d, fn[t])); gap = np.where(ok, (Y[k] - Z[k]) * cos, 9.0); same = np.zeros(len(k), bool); same[ok] = (np.abs(M["C"][M["T"][t[ok], 0]] - M["C"][M["T"][s[ok], 0]]).max(1) < .004) & (M["tag"][t[ok]] == M["tag"][s[ok]])
        m = par & (gap < .0015) & ~same & (np.linalg.norm(d, axis=1) * Z[k] < 60)
        for a, c in {tuple(sorted((int(M["tag"][p]), int(M["tag"][q])))) for p, q in zip(t[m], s[m])}: w = m & (((M["tag"][t] == a) & (M["tag"][s] == c)) | ((M["tag"][t] == c) & (M["tag"][s] == a))); fight.setdefault((M["src"][a], M["src"][c]), []).append((int(w.sum()), np.round(X[w][0], 3).tolist(), round(float(gap[w].min() * 1000), 2)))
    return back, fight, total, skipped


def size(id, cat={}):
    if not cat: j = json.loads((ROOT / "data/furniture.json").read_text()); cat.update(j.get("items", j))
    return (cat.get(id) or {}).get("size")


def stand(M, items, z0):
    """distance between the origin of every instance and the surface below it (above it for ceiling lamps)"""
    T = M["P"][M["T"]].astype(float); a, b, c = T[:, 0], T[:, 1], T[:, 2]; D = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1]); k = np.abs(D) > 1e-9; a, b, c, D = a[k], b[k], c[k], D[k]; lo, hi = np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c); bad = []
    for i in items:
        x, y = i["p"]; z = i["z"] + z0; m = np.flatnonzero((lo[:, 0] <= x) & (hi[:, 0] >= x) & (lo[:, 1] <= y) & (hi[:, 1] >= y)); A, B, C, d = a[m], b[m], c[m], D[m]
        u = ((B[:, 1] - C[:, 1]) * (x - C[:, 0]) + (C[:, 0] - B[:, 0]) * (y - C[:, 1])) / d; v = ((C[:, 1] - A[:, 1]) * (x - C[:, 0]) + (A[:, 0] - C[:, 0]) * (y - C[:, 1])) / d; k = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6); h = (u * A[:, 2] + v * B[:, 2] + (1 - u - v) * C[:, 2])[k] - z
        up = i["part"] == "lights" and i["z"] > 1; gap = min((float(q) for q in (h if up else -h) if q > -.05), default=9.0)
        if gap > .02: bad.append(f"{i['id']} at {np.round((x, y, i['z']), 2).tolist()} {'hangs' if up else 'stands'} {gap:.3f} m {'below the ceiling' if up else 'above the next surface'}")
    return bad


def atlas(f):
    """the twigs of a tree must lie where the atlas of the plants has them now"""
    import importlib.util as u
    from roof_trees import KIT, info
    p = u.spec_from_file_location("trees_common", KIT / "common.py"); m = u.module_from_spec(p); p.loader.exec_module(m); lay = m.ATL / "atlas_trees.json"
    return [] if not lay.exists() or info(f).get("atlas") == hashlib.sha256(lay.read_bytes()).hexdigest()[:16] else ["made for another layout of atlas_trees, run roof.py"]


def main():
    a = argparse.ArgumentParser(); a.add_argument("--root", default=str(ROOT)); a = a.parse_args(); root = Path(a.root); table = json.loads((ROOT / "data/materials.json").read_text()); sys.path.insert(0, str(HERE)); from roof_materials import MATERIALS; table.update(MATERIALS)
    G = load(root / "assets/geo/bld_L11.glb"); tris, bad = mesh(G, table); z0 = json.loads((ROOT / "data/levels.json").read_text())["levels"][-1]["ffl"]; M = merge(G); print(f"L11: {tris} triangles{' - over the budget' if tris > BUDGET else ''}")
    for f in sorted((root / "assets/geo").glob("bld_roof_tree_*.glb")): bad += [f"{f.name}: {q}" for q in mesh(load(f), table)[1] + atlas(f)]
    f = root / "data/instances/bld_L11.json"; items = json.loads(f.read_text())["items"] if f.exists() else []; pots = [g for i in items if i["id"].startswith("planter") and (ROOT / f"assets/furniture/{i['id']}.glb").exists() for g in place(load(ROOT / f"assets/furniture/{i['id']}.glb", 0), (*i["p"], i["z"] + z0), i["rot"], i.get("s", 1), i.get("wd"), size(i["id"]))]; loose = stand(merge(G + pots), items, z0) if items else ["no instances found"]
    for q in loose: print("  stand:", q)
    back, fight, n, inside = look(M, z0)
    for q in bad: print("  mesh:", q)
    for k, v in sorted(back.items(), key=lambda q: -sum(x[0] for x in q[1])): v.sort(reverse=True); print(f"  seen from behind: {k[0]} {k[1]}: {sum(x[0] for x in v)} px in {len(v)} views, {v[:3]}")
    for k, v in sorted(fight.items(), key=lambda q: -sum(x[0] for x in q[1])): v.sort(key=lambda x: -x[0]); print(f"  z-fighting: {k[0][0]} {k[0][1]} / {k[1][0]} {k[1][1]}: {sum(x[0] for x in v)} px, {v[:3]}")
    print(f"  {len(bad)} mesh faults, {len(loose)} loose instances, {len(back)} materials seen from behind, {len(fight)} fighting pairs in {len(views(z0))} views ({n / 1e6:.1f} M pixels), {len(inside)} of them inside of solids and ignored{': ' + str(sorted(set(inside))) if inside else ''}"); return 1 if bad or loose or back or fight else 0


if __name__ == "__main__": sys.exit(main())
