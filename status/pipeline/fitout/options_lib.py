#!/usr/bin/env python3
"""options_lib - geometry core of the office options (options.py): floor areas, groups of furniture, collision-free placement, reachability.

Frame B like the plans: metres, x along the SW facade, y up, rot = degrees counter-clockwise; at rot 0 an object looks to +y and its wall is behind it (-y).
Everything that takes up room is a box [cx, cy, half width, half depth, ux, uy, z0, z1] (u = its own x axis) with a type:

    WALL  outline of the area, partitions, columns       BODY  furniture        CLEAR  floor that has to stay free (behind a chair, in front of a cabinet)
    DOOR  swing and landing of doors                      FLAT  rugs             and a mask of the types it must not touch

The search over many positions runs in a small C function (compiled once into the scratch folder); without a compiler a slower numpy version is used."""
import copy, ctypes, hashlib, json, math, os, subprocess, sys
from pathlib import Path

import cv2
import numpy as np
from shapely.geometry import Point, Polygon

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "shell"), str(HERE.parent / "plan")]
import plans  # noqa: E402  (which building, its storeys)
from plans import OWN, floors, pt  # noqa: E402

cv2.setNumThreads(1)
DATA, WORK = pt.DATA, (pt.SCRATCH / "building" if OWN else plans.WORK) / "options"
WORK.mkdir(parents=True, exist_ok=True)
CAT = json.loads((DATA / "furniture.json").read_text())
WALL, BODY, CLEAR, FLAT, DOOR = 1, 2, 4, 8, 16
M_BODY, M_CLEAR, M_FLAT, M_WALLITEM = WALL | BODY | CLEAR | DOOR, WALL | BODY, WALL | FLAT | DOOR, WALL | BODY | DOOR
EPS, CEIL = .003, 2.95
RES = .05                                       # raster for the walking distances



def asked(a, own):
    """storeys named on the command line, otherwise all that have offices (STATUS: in the order `own`)"""
    return [x for x in a if x in floors()] or (list(own) if OWN else floors())


def made_here(level):
    """STATUS draws no furniture on its floor 1: there the layout "plan" comes from options.py as well"""
    return OWN and level == "L01"


# ------------------------------------------------------------------ kernel
_C = r"""
#include <math.h>
static int hit(const double*a,const double*b,double e){
  double dx=b[0]-a[0],dy=b[1]-a[1],r=a[2]+a[3]+b[2]+b[3];
  if(dx>r||dx<-r||dy>r||dy<-r||a[6]>=b[7]-e||b[6]>=a[7]-e)return 0;
  double c=fabs(a[4]*b[4]+a[5]*b[5]),s=fabs(a[4]*b[5]-a[5]*b[4]);
  if(fabs(dx*a[4]+dy*a[5])>=a[2]+b[2]*c+b[3]*s-e)return 0;
  if(fabs(dy*a[4]-dx*a[5])>=a[3]+b[2]*s+b[3]*c-e)return 0;
  if(fabs(dx*b[4]+dy*b[5])>=b[2]+a[2]*c+a[3]*s-e)return 0;
  if(fabs(dy*b[4]-dx*b[5])>=b[3]+a[2]*s+a[3]*c-e)return 0;
  return 1;}
static int in(double x,double y,int nv,const double*v,const int*nx){int i,c=0;
  for(i=0;i<nv;i++){const double*a=v+2*i,*b=v+2*nx[i];if((a[1]>y)!=(b[1]>y)&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0])c=!c;}return c;}
void scan(int n,const double*P,int m,const double*B,const int*mask,int k,const double*O,const int*type,int nv,const double*V,const int*nx,double e,unsigned char*out){
  for(int i=0;i<n;i++){const double*p=P+4*i;int ok=1;
    for(int j=0;j<m&&ok;j++){const double*b=B+8*j;double w[8]={p[0]+b[0]*p[2]-b[1]*p[3],p[1]+b[0]*p[3]+b[1]*p[2],b[2],b[3],b[4]*p[2]-b[5]*p[3],b[4]*p[3]+b[5]*p[2],b[6],b[7]};
      if(nv&&!in(w[0],w[1],nv,V,nx)){ok=0;break;}
      for(int q=0;q<k;q++)if((type[q]&mask[j])&&hit(w,O+8*q,e)){ok=0;break;}}
    out[i]=ok;}}
void inside(int n,const double*X,int nv,const double*V,const int*nx,unsigned char*out){for(int i=0;i<n;i++)out[i]=in(X[2*i],X[2*i+1],nv,V,nx);}
"""


def _kernel():
    f = WORK / f"kernel_{hashlib.md5(_C.encode()).hexdigest()[:10]}.so"
    if not f.exists():
        c, t = f.with_suffix(f".{os.getpid()}.c"), f.with_suffix(f".{os.getpid()}.tmp")
        c.write_text(_C)
        r = subprocess.run(["cc", "-O3", "-shared", "-fPIC", "-o", str(t), str(c), "-lm"], capture_output=True)
        c.unlink()
        if r.returncode:
            return None
        os.replace(t, f)
    return ctypes.CDLL(str(f))


try:
    K = _kernel()
except OSError:
    K = None
_p = lambda a, t: a.ctypes.data_as(ctypes.POINTER(t))


def scan(poses, boxes, mask, obs, types, ring=None, eps=EPS):
    """poses (n,4: x, y, cos, sin), boxes (m,8) in the frame of the group -> bool[n]: no box touches an obstacle whose type is in its mask, all centres inside the ring"""
    n, m, k = len(poses), len(boxes), len(obs)
    if not n:
        return np.zeros(0, bool)
    V, nx = ring if ring is not None else (np.zeros((0, 2)), np.zeros(0, np.int32))
    if K is not None:
        A = [np.ascontiguousarray(x, float) for x in (poses, boxes, obs, V)]
        I = [np.ascontiguousarray(x, np.int32) for x in (mask, types, nx)]
        out = np.zeros(n, np.uint8)
        K.scan(n, _p(A[0], ctypes.c_double), m, _p(A[1], ctypes.c_double), _p(I[0], ctypes.c_int), k, _p(A[2], ctypes.c_double), _p(I[1], ctypes.c_int), len(V),
               _p(A[3], ctypes.c_double), _p(I[2], ctypes.c_int), ctypes.c_double(eps), _p(out, ctypes.c_ubyte))
        return out.astype(bool)
    ok = np.ones(n, bool)
    for b, mk in zip(boxes, mask):
        W = place_boxes(poses, b)
        o = obs[(types & mk) > 0]
        if len(V):
            ok &= inside(W[:, :2], ring)
        if len(o):
            d = o[None, :, :2] - W[:, None, :2]
            c, s = np.abs(W[:, None, 4] * o[None, :, 4] + W[:, None, 5] * o[None, :, 5]), np.abs(W[:, None, 4] * o[None, :, 5] - W[:, None, 5] * o[None, :, 4])
            pr = lambda q, i, j: np.abs(d[..., 0] * q[..., i] + d[..., 1] * q[..., j])
            w, q = W[:, None], o[None]
            h = (pr(w, 4, 5) < w[..., 2] + q[..., 2] * c + q[..., 3] * s - eps) & (np.abs(d[..., 1] * w[..., 4] - d[..., 0] * w[..., 5]) < w[..., 3] + q[..., 2] * s + q[..., 3] * c - eps) & \
                (pr(q, 4, 5) < q[..., 2] + w[..., 2] * c + w[..., 3] * s - eps) & (np.abs(d[..., 1] * q[..., 4] - d[..., 0] * q[..., 5]) < q[..., 3] + w[..., 2] * s + w[..., 3] * c - eps) & \
                (w[..., 6] < q[..., 7] - eps) & (q[..., 6] < w[..., 7] - eps)
            ok &= ~h.any(1)
    return ok


def inside(X, ring):
    V, nx = ring
    X = np.ascontiguousarray(X, float).reshape(-1, 2)
    if K is not None:
        V, nx, out = np.ascontiguousarray(V, float), np.ascontiguousarray(nx, np.int32), np.zeros(len(X), np.uint8)
        K.inside(len(X), _p(X, ctypes.c_double), len(V), _p(V, ctypes.c_double), _p(nx, ctypes.c_int), _p(out, ctypes.c_ubyte))
        return out.astype(bool)
    a, b = V, V[nx]
    x, y = X[:, 0, None], X[:, 1, None]
    c = ((a[:, 1] > y) != (b[:, 1] > y)) & (x < (b[:, 0] - a[:, 0]) * (y - a[:, 1]) / np.where(b[:, 1] == a[:, 1], 1e-12, b[:, 1] - a[:, 1]) + a[:, 0])
    return c.sum(1) % 2 == 1


# ------------------------------------------------------------------ small geometry
rad = math.radians
V2 = lambda *a: np.array(a, float)
unit = lambda v: np.asarray(v, float) / max(1e-12, math.hypot(*v))
left = lambda u: V2(-u[1], u[0])


def pose(x, y, deg):
    return V2(x, y, math.cos(rad(deg)), math.sin(rad(deg)))


def B(cx, cy, w, d, r=0, z0=0., z1=1.):
    return [cx, cy, w / 2, d / 2, math.cos(rad(r)), math.sin(rad(r)), z0, z1]


def place_boxes(P, b):
    """box(es) b in the frame of poses P -> world boxes (broadcast over the first axis)"""
    P, b = np.asarray(P, float), np.asarray(b, float)
    c, s = P[..., 2], P[..., 3]
    out = np.stack(np.broadcast_arrays(P[..., 0] + b[..., 0] * c - b[..., 1] * s, P[..., 1] + b[..., 0] * s + b[..., 1] * c, b[..., 2], b[..., 3],
                                       b[..., 4] * c - b[..., 5] * s, b[..., 4] * s + b[..., 5] * c, b[..., 6], b[..., 7]), -1)
    return out


def move(p, T):
    """a point, or a tuple of alternatives, through T"""
    return tuple(T(q) for q in p) if isinstance(p[0], tuple) else T(p)


def corners(b):
    """(n,8) -> (n,4,2)"""
    b = np.asarray(b, float).reshape(-1, 8)
    u, v = b[:, 4:6] * b[:, 2:3], np.stack([-b[:, 5], b[:, 4]], -1) * b[:, 3:4]
    c = b[:, :2]
    return np.stack([c - u - v, c + u - v, c + u + v, c - u + v], 1)


def seg_box(a, b, t, off=0., z=(0, CEIL)):
    """wall a-b as a box; off = shift to its left"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = math.dist(a, b)
    u = (b - a) / max(L, 1e-9)
    c = (a + b) / 2 + left(u) * off
    return [c[0], c[1], L / 2, t / 2, u[0], u[1], z[0], z[1]]


def poly_box(g, z=(0, CEIL)):
    """smallest box around a polygon"""
    q = np.array(g.minimum_rotated_rectangle.exterior.coords)[:4]
    a, b = q[1] - q[0], q[2] - q[1]
    c = q.mean(0)
    u = unit(a)
    return [c[0], c[1], np.linalg.norm(a) / 2, np.linalg.norm(b) / 2, u[0], u[1], z[0], z[1]]


def ring_of(P):
    """polygon with holes -> vertices and index of the next one"""
    V, nx, k = [], [], 0
    for q in ([P] if P.geom_type == "Polygon" else list(P.geoms)):
        for r in (q.exterior, *q.interiors):
            c = list(r.coords)[:-1]
            V += c
            nx += [k + (i + 1) % len(c) for i in range(len(c))]
            k += len(c)
    return np.array(V, float).reshape(-1, 2), np.array(nx, np.int32)


def parts(g):
    return sorted([q for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and q.area > 1e-4], key=lambda q: -q.area)


class Edge:
    """piece of an outline: a -> b with the floor on its left.  kind wall | part | pglass | glass | punched | gap; `at` = positions along it where a
    partition may meet the facade: list of (from, to); `win` = windows of a wall with punched openings"""
    __slots__ = ("a", "b", "u", "n", "L", "kind", "at", "win", "side")

    def __init__(s, a, b, kind="wall", at=(), win=(), side=None):
        s.a, s.b = np.asarray(a, float), np.asarray(b, float)
        s.L = math.dist(a, b)
        s.u = (s.b - s.a) / max(s.L, 1e-9)
        s.n = left(s.u)
        s.kind, s.at, s.win, s.side = kind, list(at), list(win), side

    glazed = property(lambda s: s.kind in ("glass", "punched"))
    solid = property(lambda s: s.kind in ("wall", "part"))
    rot = property(lambda s: math.degrees(math.atan2(s.u[1], s.u[0])))

    def p(s, d, h=0.):
        return s.a + s.u * d + s.n * h

    def __repr__(s):
        return f"<{s.kind} {s.a.round(2)}-{s.b.round(2)} {s.side or ''}>"


# ------------------------------------------------------------------ groups of furniture
_FLATS = ("rug_rect", "rug_round")
_MOUNT = ("tv_wall", "towel_dispenser", "whiteboard", "wall_art_a", "wall_art_b", "wall_art_c", "kitchen_wall_units", "kitchen_splash", "gallery_painting", "gallery_painting_b", "gallery_painting_c", "lobby_screen", "acoustic_panel", "acoustic_slats")


def extent(id, wd=None, s=1.):
    """(x0, y0, z0, x1, y1, z1) of a model at rot 0"""
    c = CAT[id]
    w, d, h = c["size"]
    b = c.get("bbox") or [[-w / 2, -d / 2, 0], [w / 2, d / 2, h]]
    (x0, y0, z0), (x1, y1, z1) = b
    if wd:
        k = c.get("stretch")
        if k:
            x0, x1 = -wd[0] / 2, wd[0] / 2
            if k == "wd":
                y0, y1 = -wd[1] / 2, wd[1] / 2
        elif abs(wd[0] / w - 1) > .06:                 # the renderer scales such a model as a whole
            s *= wd[0] / w
    return x0 * s, y0 * s, z0 * s, x1 * s, y1 * s, z1 * s


class Group:
    """furniture that belongs together, in its own frame.  it() adds an item; body/clear/reach describe the floor it needs: by default every standing item
    is a body.  hull=True: the bodies are given by hand with body() (faster, for large groups)"""

    def __init__(s, tag="", hull=False):
        s.tag, s.hull, s.items, s.boxes, s.mask, s.type, s.acc, s.zones, s.meta = tag, hull, [], [], [], [], [], [], {}

    def it(s, id, x, y, r=0, w=None, d=None, z=0, solid=None, **more):
        if id not in CAT:
            raise KeyError(id)
        e = {"id": id, "p": [x, y], "rot": r}
        if w or d:
            e["wd"] = [w or CAT[id]["size"][0], d or CAT[id]["size"][1]]
        if z:
            e["z"] = z
        e.update(more)
        s.items.append(e)
        if solid is False or (s.hull and solid is None):
            return s
        x0, y0, z0, x1, y1, z1 = extent(id, e.get("wd"), more.get("s", 1.))
        flat, hang = id in _FLATS, id in _MOUNT
        c, n = math.cos(rad(r)), math.sin(rad(r))
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        s.boxes.append([x + mx * c - my * n, y + mx * n + my * c, (x1 - x0) / 2, (y1 - y0) / 2, c, n, z + z0, z + z1])
        s.mask.append(M_FLAT if flat else M_WALLITEM if hang or z else M_BODY)
        s.type.append(FLAT if flat else BODY)
        return s

    def body(s, cx, cy, w, d, r=0, z0=0., z1=1.):
        s.boxes.append(B(cx, cy, w, d, r, z0, z1)), s.mask.append(M_BODY), s.type.append(BODY)
        return s

    def clear(s, cx, cy, w, d, r=0, z1=2.0):
        s.boxes.append(B(cx, cy, w, d, r, 0., z1)), s.mask.append(M_CLEAR), s.type.append(CLEAR)
        return s

    def reach(s, *pts):
        """points one must be able to walk to"""
        s.acc += [tuple(map(float, p)) for p in pts]
        return s

    def reach_any(s, *pts):
        """one of these points is enough"""
        s.acc.append(tuple(tuple(map(float, p)) for p in pts))
        return s

    def zone(s, kind, x0, y0, x1, y1):
        s.zones.append((kind, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))
        return s

    def put(s, o, x=0., y=0., r=0.):
        """add another group"""
        q = pose(x, y, r)
        T = lambda p: (x + p[0] * q[2] - p[1] * q[3], y + p[0] * q[3] + p[1] * q[2])
        for e in o.items:
            s.items.append({**e, "p": list(T(e["p"])), "rot": e["rot"] + r, **({"sink": list(T(e["sink"]))} if "sink" in e else {})})
        s.boxes += place_boxes(q[None], np.array(o.boxes, float)).tolist() if o.boxes else []
        s.mask += o.mask
        s.type += o.type
        s.acc += [move(p, T) for p in o.acc]
        s.zones += [(k, [T(p) for p in z]) for k, z in o.zones]
        return s

    def mirror(s):
        """left-right mirrored copy (handed models change sides)"""
        g = Group(s.tag, s.hull)
        swap = {"sofa_corner": "sofa_corner_r", "sofa_corner_r": "sofa_corner"}
        for e in s.items:
            q = {**e, "p": [-e["p"][0], e["p"][1]], "rot": -e["rot"], "id": swap.get(e["id"], e["id"])}
            if e["id"].startswith("kitchen_counter") and not e["id"].endswith("_s"):
                q["v"] = {0: 2, 2: 0}.get(e.get("v", 0), e.get("v", 0))
            if "sink" in e:
                q["sink"] = [-e["sink"][0], e["sink"][1]]
            g.items.append(q)
        g.boxes = [[-b[0], b[1], b[2], b[3], b[4], -b[5], b[6], b[7]] for b in s.boxes]
        g.mask, g.type, g.acc, g.meta = list(s.mask), list(s.type), [move(p, lambda q: (-q[0], q[1])) for p in s.acc], dict(s.meta)
        g.zones = [(k, [(-a, b) for a, b in z][::-1]) for k, z in s.zones]
        return g

    def ext(s, what=BODY | CLEAR):
        """x0, y0, x1, y1 of the boxes of a type"""
        b = [q for q, t in zip(s.boxes, s.type) if t & what]
        c = corners(b).reshape(-1, 2) if b else np.zeros((1, 2))
        return (*c.min(0), *c.max(0))


# ------------------------------------------------------------------ floor areas
class Space:
    """an area that is furnished: polygon P (net floor, may have holes), its edges, and everything that already stands in it"""

    def __init__(s, P, edges, solids=(), entry=(), axis=0.):
        s.P, s.edges, s.axis = P, edges, axis
        s.ring = ring_of(P)
        # furniture keeps 5 cm from the glass and the facade frames
        s.obs = np.array([seg_box(e.a, e.b, *((.21, -.055) if e.glazed else (.16, -.08))) for e in edges] + list(solids), float).reshape(-1, 8)
        s.typ = np.full(len(s.obs), WALL, np.int32)
        s.items, s.zones, s.groups, s.acc = [], [], [], []
        s.entry = [tuple(e) for e in entry]
        x0, y0, x1, y1 = P.bounds
        s.o = np.array((x0 - .2, y0 - .2))
        s.size = (int((x1 - x0 + .4) / RES) + 1, int((y1 - y0 + .4) / RES) + 1)
        m = np.zeros(s.size[::-1], np.uint8)
        for q in parts(P):
            cv2.fillPoly(m, [s.px(r.coords) for r in (q.exterior, *q.interiors)], 1, shift=4)
        for b in solids:
            cv2.fillConvexPoly(m, s.px(corners([b])[0]), 0, shift=4)
        s.free = m                                    # 1 = floor that can be walked on

    def px(s, c):
        return np.round(((np.asarray(c, float)[:, :2] - s.o) / RES - .5) * 16).astype(np.int32)

    def cell(s, p):
        return int((p[1] - s.o[1]) / RES), int((p[0] - s.o[0]) / RES)

    def copy(s):
        q = copy.copy(s)
        q.items, q.zones, q.groups, q.acc, q.entry = list(s.items), list(s.zones), list(s.groups), list(s.acc), list(s.entry)
        q.free = s.free.copy()
        return q

    # -- obstacles
    def block(s, boxes, type):
        """add obstacles that are no furniture: door swings, landings, aisles"""
        b = np.array(boxes, float).reshape(-1, 8)
        s.obs = np.concatenate([s.obs, b])
        s.typ = np.concatenate([s.typ, np.full(len(b), type, np.int32)])
        if type & (WALL | BODY):
            for c in corners(b[b[:, 6] < 1.9]):
                cv2.fillConvexPoly(s.free, s.px(c), 0, shift=4)
        return s

    def fits(s, g, poses, eps=EPS):
        poses = np.atleast_2d(np.asarray(poses, float))
        return scan(poses, np.array(g.boxes, float).reshape(-1, 8), np.array(g.mask, np.int32), s.obs, s.typ, s.ring, eps)

    # -- walking
    def walk(s, free=None, r=.45):
        """mask of the points a person of radius r can stand on, coming from the entrance"""
        free = s.free if free is None else free
        d = cv2.distanceTransform(free, cv2.DIST_L2, 3)
        core = (d >= (r - .02) / RES).astype(np.uint8)
        n, lab = cv2.connectedComponents(core, connectivity=8)
        keep = None
        for e in s.entry:
            i, j = s.cell(e)
            a = max(0, i - 9), max(0, j - 9)
            w = lab[a[0]:i + 10, a[1]:j + 10]
            v = w[w > 0]
            if len(v):
                k = np.bincount(v).argmax()
                keep = lab == k if keep is None else keep | (lab == k)
        return keep if keep is not None else np.zeros(core.shape, bool)

    def reached(s, walk, pts, near=.28):
        k = int(near / RES)

        def ok(p):
            i, j = s.cell(p)
            return walk[max(0, i - k):i + k + 1, max(0, j - k):j + k + 1].any()
        return all(any(map(ok, p)) if isinstance(p[0], tuple) else ok(p) for p in pts)

    def world(s, g, P):
        """group at pose P -> boxes, points to reach"""
        b = place_boxes(np.asarray(P)[None], np.array(g.boxes, float).reshape(-1, 8))
        acc = [move(p, lambda q: (P[0] + q[0] * P[2] - q[1] * P[3], P[1] + q[0] * P[3] + q[1] * P[2])) for p in g.acc]
        return b, acc

    aisle = .45                                        # half the width of the ways that stay free when something is placed (large offices: more)

    def reachable(s, g, P, r=.45, base=None, late=()):
        """would everything still be within reach if the group stood at P?  base: the points to look at besides those of the group (None = all),
        late: points that are reached through a narrower place"""
        b, acc = s.world(g, P)
        free = s.free.copy()
        for c, t, q in zip(corners(b), g.type, b):
            if t == BODY and q[6] < 1.9:
                cv2.fillConvexPoly(free, s.px(c), 0, shift=4)
        w = s.walk(free, r)
        if not s.reached(w, s.acc if base is None else base):
            return False
        own = s.reached(w, acc)
        if own and not late or not own and r < .46:
            return own
        return s.reached(s.walk(free, .44 if r < .5 else .46), acc + list(late))

    # -- placing
    def add(s, g, P, zone=True):
        """put a group down"""
        P = np.asarray(P, float)
        deg = math.degrees(math.atan2(P[3], P[2]))
        b, acc = s.world(g, P)
        s.obs, s.typ = np.concatenate([s.obs, b]), np.concatenate([s.typ, np.array(g.type, np.int32)])
        for c, t, q in zip(corners(b), g.type, b):
            if t == BODY and q[6] < 1.9:
                cv2.fillConvexPoly(s.free, s.px(c), 0, shift=4)
        T = lambda p: [P[0] + p[0] * P[2] - p[1] * P[3], P[1] + p[0] * P[3] + p[1] * P[2]]
        for e in g.items:
            q = {**e, "p": T(e["p"]), "rot": (e["rot"] + deg) % 360}
            if "sink" in e:
                q["sink"] = T(e["sink"])
            s.items.append(q)
        s.acc += acc
        if zone:
            s.zones += [(k, [T(p) for p in z]) for k, z in g.zones]
        s.groups.append((g.tag, P, g))
        return s

    def best(s, g, poses, cost=None, tries=30, r=None, reach=True):
        """cheapest pose without collision from which everything stays within reach, or None.  g: a group or a list of alternatives (first that fits)"""
        base, late, r = None, [], r or s.aisle
        for q in g if isinstance(g, (list, tuple)) else [g]:
            q = q() if callable(q) else q
            P = poses(q) if callable(poses) else poses
            P = np.atleast_2d(np.asarray(P, float))
            if not P.size:
                continue
            P = P[s.fits(q, P)]
            if not len(P):
                continue
            c = np.asarray(cost(P, q) if cost else np.arange(len(P)), float)
            c = c.copy()
            for _ in range(tries):
                i = int(c.argmin())
                if c[i] > 1e6:
                    break
                if reach and base is None:              # what is only reached through a narrower place must stay so, but does not stop everything else
                    w = s.walk(r=r)
                    ok = [s.reached(w, [a]) for a in s.acc]
                    base = [a for a, k in zip(s.acc, ok) if k]
                    if not all(ok):
                        w = s.walk(r=.44 if r < .5 else .46)
                        late = [a for a, k in zip(s.acc, ok) if not k and s.reached(w, [a])]
                if not reach or s.reachable(q, P[i], r, base, late):
                    return q, P[i], float(c[i])
                c[(np.abs(P[:, :2] - P[i, :2]).sum(1) < .28) & (P[:, 2:] @ P[i, 2:] > .99)] = 1e9      # the neighbours would fail as well
        return None

    def place(s, g, poses, cost=None, **k):
        f = s.best(g, poses, cost, **k)
        if f:
            s.add(f[0], f[1])
        return f

    # -- positions
    def along(s, kinds=("wall", "part"), step=.1, gap=.01, ends=.0, minlen=.3):
        """poses with the back (y = back edge of the group's bodies) against walls: function of the group.  Both ends and the middle of a wall are always tried"""
        E = [e for e in s.edges if e.kind in kinds and e.L >= minlen]

        def f(g):
            x0, y0, x1, y1 = g.ext(BODY)
            out = []
            for e in E:
                lo, hi = -x0 + ends, e.L - x1 - ends
                if hi < lo - 1e-6:                    # longer than the wall: may still stand in front of a short piece
                    if e.L <= (x1 - x0) * .6:
                        continue
                    d = np.array([(lo + hi) / 2])
                else:
                    d = np.append(np.arange(lo, hi, step), [hi, (lo + hi) / 2])
                q = np.empty((len(d), 4))
                q[:, :2] = e.a + e.n * (-y0 + gap) + d[:, None] * e.u
                q[:, 2:] = e.u
                out.append(q)
            return np.concatenate(out) if out else np.zeros((0, 4))
        return f

    def grid(s, step=.1, rots=(0, 90, 180, 270), axis=None, region=None):
        """poses on a grid that follows the axis of the area and touches its limits exactly"""
        a = s.axis if axis is None else axis

        def f(g):
            out = []
            u = V2(math.cos(rad(a)), math.sin(rad(a)))
            v = left(u)
            c = np.array(region if region is not None else s.ring[0], float)
            lo = (c @ u).min(), (c @ v).min()
            hi = (c @ u).max(), (c @ v).max()
            bx = np.array([q for q, t in zip(g.boxes, g.type) if t & (BODY | CLEAR)], float).reshape(-1, 8)
            for r in rots:
                w = corners(place_boxes(pose(0, 0, r)[None], bx)).reshape(-1, 2) if len(bx) else np.zeros((1, 2))
                m0, m1 = w.min(0), w.max(0)
                ax = [_steps(lo[k] - m0[k] + .01, hi[k] - m1[k] - .01, step) for k in (0, 1)]
                if not len(ax[0]) or not len(ax[1]):
                    continue
                X, Y = np.meshgrid(*ax)
                X, Y = X.ravel(), Y.ravel()
                q = pose(0, 0, r + a)
                out.append(np.stack([X * u[0] + Y * v[0], X * u[1] + Y * v[1], np.full(len(X), q[2]), np.full(len(X), q[3])], 1))
            return np.concatenate(out) if out else np.zeros((0, 4))
        return f

    # -- distances of points
    def dist(s, X, kinds):
        """distance of points to the edges of some kinds"""
        X = np.asarray(X, float)[:, :2]
        d = np.full(len(X), 99.)
        for e in s.edges:
            if e.kind in kinds:
                t = np.clip((X - e.a) @ e.u, 0, e.L)
                d = np.minimum(d, np.hypot(*(X - (e.a + t[:, None] * e.u)).T))
        return d


def _steps(lo, hi, step):
    if hi < lo - 1e-6:
        return np.zeros(0)
    n = max(1, int(round((hi - lo) / step)))
    return np.linspace(lo, hi, n + 1) if hi - lo > 1e-6 else np.array([lo])


def away(P, pts):
    """distance of poses to the nearest of some points"""
    P, Q = np.asarray(P, float)[:, None, :2], np.asarray(pts, float).reshape(-1, 2)[None]
    return np.sqrt(((P - Q) ** 2).sum(-1)).min(1) if Q.size else np.full(len(P), 99.)


# ------------------------------------------------------------------ offices
class Door:
    """a door of the building at the edge of an office: c = middle on the wall face, n = into the office"""
    __slots__ = ("id", "c", "n", "w", "role", "swing", "in_")

    def __init__(s, id, c, n, w, role, swing):
        s.id, s.c, s.n, s.w, s.role, s.swing = id, c, n, w, role, swing

    def landing(s, depth):
        """floor in front of the door"""
        p = s.c + s.n * depth / 2
        u = left(s.n)
        return [p[0], p[1], s.w / 2 + .1, depth / 2, u[0], u[1], 0, 2.1]


def _swing_boxes(d):
    """squares around the quarter circles of the leaves"""
    out = []
    for h, tip, o in pt.door_swing(d):
        h, tip, o = map(np.array, (h, tip, o))
        a, b = tip - h, o - h
        L = np.linalg.norm(b)
        out.append((h + unit(a) * L / 2 + b / 2, L, unit(a)))
    return [[c[0], c[1], L / 2, L / 2, u[0], u[1], 0, 2.1] for c, L, u in out]


def holes(f):
    """doors in a solid outer wall: no partition ends there (STATUS keeps its layouts, they were made without this)"""
    return [d for d in f.get("doors") or [] if not OWN and d.get("s0") is not None and d.get("s1") is not None]


def tidy(P, w=.07):
    """outline of an office without slits: ends of partitions run on into the outer wall where a plan was read from a drawing"""
    Q = [q for q in parts(P.buffer(-w, join_style=2).buffer(w, join_style=2).intersection(P).simplify(.004)) if q.area > .5 * P.area]
    if not Q:
        return P
    q = Q[0]
    return q if q.exterior.is_ccw else Polygon(np.array(q.exterior.coords)[::-1], [h.coords for h in q.interiors])


class Office:
    def __init__(s, o, L):
        s.id, s.level, s.area, s.raw = o["id"], o["level"], float(o.get("area") or 0), o
        s.P = Polygon(o["poly"], o.get("holes") or []).buffer(0)
        s.P = Polygon(np.array(s.P.exterior.coords)[::-1], [h.coords for h in s.P.interiors]) if not s.P.exterior.is_ccw else s.P
        if not OWN:
            s.P = tidy(s.P)
        s.area = s.P.area if made_here(s.level) else s.area or s.P.area
        s.edges = [e for r in (s.P.exterior, *s.P.interiors) for e in s._edges(r, L)]
        s.solids, s.columns = [], []
        for q in L["solids"] + [w for w in L["walls"] if pt.full_height(w)]:
            g = (pt.solid_poly(q) if "a" not in q else pt.wall_poly(q)).intersection(s.P.buffer(-.004))
            for g in parts(g):
                if g.area > .004 and min(np.ptp(np.array(g.minimum_rotated_rectangle.exterior.coords), 0)) > .02:
                    s.columns.append(g)
                    s.solids.append(poly_box(g))
        s.fixtures = []
        for f in L.get("fixtures", []):
            if f["id"] in CAT and s.P.contains(Point(f["p"])):
                x0, y0, z0, x1, y1, z1 = extent(f["id"], f.get("wd"))
                s.fixtures.append(place_boxes(pose(*f["p"], f.get("rot", 0)), [(x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2, 1, 0, z0 + f.get("z", 0), z1 + f.get("z", 0)]).tolist())
        s.doors = s._doors(o, L)
        s.main = min((d for d in s.doors if d.role == "entry"), key=lambda d: math.dist(d.c, o.get("entry") or d.c), default=None)
        s.water = []                              # (point, how far a sink may be from it)
        s.eyes = [v["eye"][:2] for v in o.get("views", [])]
        a = sorted(s.edges, key=lambda e: -e.L * (1.5 if e.glazed else 1))[0]
        s.axis = 0. if any(abs(math.sin(rad(2 * e.rot))) < .01 for e in s.edges if e.L > 3) else a.rot % 90

    def _edges(s, ring, L):
        c = np.array(ring.coords)
        for a, b in zip(c[:-1], c[1:]):
            if math.dist(a, b) < .003:
                continue
            e = Edge(a, b)
            for f in L["facade"]:                     # one edge may lie on several facade lines
                fa, fb = V2(*f["a"]), V2(*f["b"])
                u, M = unit(fb - fa), math.dist(fa, fb)
                n = left(u)
                fa = fa + n * f["depth"]
                o = (e.a - fa) @ u
                if abs((e.a - fa) @ n) > .04 or abs((e.b - fa) @ n) > .04 or e.u @ u < .999 or min(o + e.L, M) - max(o, 0) < .1:
                    continue
                e.side = e.side or f["id"]
                if f["kind"] == "punched":
                    e.kind, w = "punched", sorted((q["s0"] - o, q["s1"] - o) for q in f["windows"] + holes(f))
                    e.win = [q for q in w if q[1] > .05 and q[0] < e.L - .05]
                    lim = [-9] + [v for q in w for v in q] + [e.L + 9]
                    e.at = [(max(p + .09, 0), min(q - .09, e.L)) for p, q in zip(lim[::2], lim[1::2]) if min(q - .09, e.L) > max(p + .09, 0)]
                else:
                    e.kind = "glass"
                    e.at = sorted(e.at + [(v - o, v - o) for v in f["stations"] if .3 < v - o < e.L - .3])
            yield e

    def _doors(s, o, L):
        out = []
        own = set(o.get("doors") or [])
        cand = [dict(d, role="shelter" if d["kind"] == "shelter" else "entry" if d["id"] in own else "other") for d in L["doors"] if d.get("leaf") not in ("cupboard", "cubicle") and d["kind"] != "elevator"]
        cand += [dict(d, role="terrace") for f in L["facade"] for d in f.get("doors", [])]
        for d in cand:
            c = V2(*d["c"])
            for e in s.edges:
                t, h = (c - e.a) @ e.u, (c - e.a) @ e.n
                if -.35 < h < .06 and .2 < t < e.L - .2:
                    lv = pt.door_swing(d)
                    w = d["w"]
                    if lv and abs(unit(np.array(lv[0][1]) - lv[0][0]) @ e.u) < .8:
                        continue                      # a door in a wall across
                    inw = [b for b in _swing_boxes(d) if (V2(*b[:2]) - e.a) @ e.n > 0]
                    role = "entry" if d["role"] == "other" and not own else d["role"]
                    out.append(Door(d["id"], e.p(t), e.n, w, role, inw))
                    break
        return out

    def entries(s, P=None):
        """where walks begin: the main door, and those entrances that have no way to it through the empty office"""
        if s._linked is None:
            S = Space(s.P, s.edges, s.solids + s.fixtures, [s.main.c + s.main.n * .55] if s.main else [], s.axis)
            w = S.walk(r=.45)
            s._linked = {d.id for d in s.doors if d.role == "entry" and S.reached(w, [tuple(d.c + d.n * .6)])}
        P = s.P if P is None else P
        E = [d for d in s.doors if d.role == "entry" and P.distance(Point(d.c + d.n * .5)) < .05]
        return [d.c + d.n * .55 for d in E if d is s.main or d.id not in s._linked] or [d.c + d.n * .55 for d in E]

    _linked = None

    def space(s):
        S = Space(s.P, s.edges, s.solids + s.fixtures, s.entries(), s.axis)
        for d in s.doors:
            S.block(d.swing + [d.landing({"entry": 1.5, "shelter": 1.25, "other": 1.2, "terrace": 1.2}[d.role])], DOOR)
            S.acc.append(tuple(d.c + d.n * .6))
        return S


def many(fn, todo, n):
    """results as they come in; a helper that is killed (memory) ends the run with an error instead of letting it wait for ever"""
    if n < 2 or len(todo) < 2:
        yield from map(fn, todo)
        return
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from multiprocessing import get_context
    with ProcessPoolExecutor(min(n, len(todo)), get_context("fork")) as pool:
        for f in as_completed([pool.submit(fn, j) for j in todo]):
            yield f.result()


def load(level):
    """all offices of a floor with doors, columns, allowed partition positions and water connections"""
    L = pt.load_level(level)
    out = [Office(o, L) for o in json.loads((DATA / "offices.json").read_text()) if o["level"] == level]
    f = DATA / f"layouts/{level}.json"
    Y = json.loads(f.read_text()) if f.exists() else {}
    sinks = [(k, i["sink"]) for k, v in Y.items() if isinstance(v, dict) for i in (v.get("plan") or {}).get("items", []) if "sink" in i]
    wet = [i["p"] for i in L.get("fixtures", []) if i["id"].startswith(("wc_pan", "basin", "kitchen_counter", "urinal"))]
    for o in out:
        o.water = [(tuple(p), 2.6) for k, p in sinks if k == o.id] if not made_here(level) else []
        o.water += [(tuple(p), 1.6) for k, p in sinks if k != o.id and o.P.distance(Point(p)) < 1.2]
        o.water += [(tuple(p), 1.7) for p in wet if o.P.distance(Point(p)) < 1.3]
        o.drawn = (Y.get(o.id) or {}).get("plan")
    return out, L
