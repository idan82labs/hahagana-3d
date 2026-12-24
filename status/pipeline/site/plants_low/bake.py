"""Card baker: builds a small high-poly scene (leaf images on curved meshes + vertex coloured stems / petals), looks at it straight from above
(orthographic, camera on +z, card = xy plane, stem base at (0,0), growth = +y) and renders albedo+alpha, tangent normal and AO/roughness/translucency with Cycles.

    s = Scene(seed); s.leaf("box0", at=(0,0,0), dir=(0,1,0), up=(0,0,1), length=.05); s.tube(...); s.petal(...)
    bake("cell", s, window=(x0, y0, x1, y1), ppm=1400)   ->  CELL/<cell>.npz + entry in CELL/cells.json
"""
import json, math, time, zlib
import bpy, cv2
import numpy as np
from common import *

J = json.loads((LEAF / "leaves.json").read_text())
_alpha = {}
KEEP = {"vinl": .30, "rhod": .45, "lilac": .35, "beech": .55, "lant": .7, "box": .7, "dog": .5, "gaz": 1, "ivy": .8, "seed": .8, "brome": .8}   # share of the scan's own hue variation that survives a colour change


def leaf_image(name):
    """scan with its hue variation reduced, so that recolouring by a per-channel gain does not turn pale veins blue"""
    z = np.load(LEAF / f"{name}.npz"); k = next((v for q, v in KEEP.items() if name.startswith(q)), .8)
    if k >= 1: return z, z["rgb"]
    c = srgb2lin(z["rgb"] / 255.); m = np.asarray(J[name]["mean"]); w = np.array([.25, .65, .10]); L = np.maximum((c * w).sum(-1, keepdims=True), 1e-5); r = (c / L) / (m / (m @ w)); return z, (np.clip(lin2srgb(np.clip(m / (m @ w) * L * (1 + (np.clip(r, 0, 4) - 1) * k), 0, 1)), 0, 1) * 255 + .5).astype(np.uint8)


def unit(v): v = np.asarray(v, float); return v / max(1e-12, np.linalg.norm(v))


def frame(d, up):
    """rotation matrix with columns (side, along, normal)"""
    y = unit(d); z = np.asarray(up, float) - y * (np.asarray(up, float) @ y); z = unit(z) if np.linalg.norm(z) > 1e-6 else unit(np.cross(y, (1, .3, .2))); return np.stack([np.cross(y, z), y, z], 1)


def rot(axis, a):
    k = unit(axis); K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]]); return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def curve(p0, d0, length, bend=(0, 0, 0), n=8, wobble=0.0, rng=None):
    """polyline that starts in direction d0 and turns towards `bend` (vector added over the whole length)"""
    p, d, o = np.asarray(p0, float), unit(d0), [np.asarray(p0, float)]; st = length / n
    for i in range(n):
        d = unit(d + np.asarray(bend, float) / n + (rng.normal(size=3) * wobble / n ** .5 if rng is not None and wobble else 0)); p = p + d * st; o.append(p)
    return np.array(o)


def along(pts, t):
    """point and tangent at parameter t (0..1)"""
    n = len(pts) - 1; f = np.clip(t, 0, 1) * n; i = min(int(f), n - 1); return pts[i] + (pts[i + 1] - pts[i]) * (f - i), unit(pts[i + 1] - pts[i])


class Scene:
    def __init__(self, seed=0): self.rng = np.random.default_rng(zlib.crc32(str(seed).encode())); self.img, self.vc = {}, [[], [], [], [], 0]

    # ---- textured leaves
    def leaf(self, name, at, dir, up, length, curl=0.0, fold=0.0, twist=0.0, tint=(1, 1, 1), wide=1.0, wave=0.0, seg=(4, 8), var=.10, gain=None, side=0.0):
        """curl: total bend along the leaf (rad, + = tip drops away from `up`), fold: V-fold along the midrib (rad), gain: target mean linear colour"""
        w, h = J[name]["px"]; bx, by = J[name]["base"]; nx, ny = seg; u, v = np.meshgrid(np.linspace(0, 1, nx + 1), np.linspace(0, 1, ny + 1)); asp = w / h
        if name not in _alpha: _alpha[name] = np.load(LEAF / f"{name}.npz")["a"]
        x = (u - bx) * asp * length * wide; t = (v - by); a = curl * t; s = t * length
        if abs(curl) > 1e-3: R = length / curl; Y, Z = R * np.sin(a), -R * (1 - np.cos(a))
        else: Y, Z = s, np.zeros_like(s)
        X = x * math.cos(fold) + side * length * t ** 2; Zf = np.abs(x) * math.sin(fold) + wave * length * np.sin(t * 9 + self.rng.uniform(0, 6)) * (np.abs(u - bx) * 2) ** 1.5; Y, Z = Y + Zf * np.sin(a), Z + Zf * np.cos(a)
        if twist: c, q = np.cos(twist * t), np.sin(twist * t); X, Z = X * c - Z * q, X * q + Z * c
        F = frame(dir, up); P = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1) @ F.T + np.asarray(at, float); A = _alpha[name]; H, W = A.shape; f = []
        for j in range(ny):
            for i in range(nx):
                if A[int((1 - (j + 1) / ny) * H):int((1 - j / ny) * H) + 1, int(i / nx * W):int((i + 1) / nx * W) + 1].max() > 40: k = j * (nx + 1) + i; f.append((k, k + 1, k + nx + 2, k + nx + 1))
        g = np.ones(3) if gain is None else np.asarray(gain, float) / np.maximum(J[name]["mean"], 1e-4); r = self.rng.normal(size=2) * var; g = g * np.asarray(tint, float) * (1 + r[0]) * np.array([1 + r[1] * .6, 1, 1 - r[1] * .4])
        b = self.img.setdefault(name, [[], [], [], [], 0]); b[0].append(P); b[1].append(np.stack([u.ravel(), v.ravel()], 1)); b[2].append(np.tile(g, (len(P), 1))); b[3].append(np.array(f, np.int64).reshape(-1, 4) + b[4]); b[4] += len(P)

    # ---- vertex coloured geometry
    def mesh(self, P, F, col, rough=.7, trans=.4):
        """F = quads (N,4) (repeat last index for triangles); col = linear rgb, (3,) or (n,3)"""
        P = np.asarray(P, float); v = self.vc; v[0].append(P); v[1].append(np.broadcast_to(np.asarray(col, float), (len(P), 3))); v[2].append(np.broadcast_to(np.stack([np.broadcast_to(rough, len(P)), np.broadcast_to(trans, len(P))], 1), (len(P), 2))); v[3].append(np.asarray(F, np.int64).reshape(-1, 4) + v[4]); v[4] += len(P)

    def tube(self, pts, r, col, col2=None, seg=6, rough=.7, trans=.15, noise=.08):
        pts = np.asarray(pts, float); n = len(pts); r = np.broadcast_to(np.interp(np.linspace(0, 1, n), np.linspace(0, 1, np.size(r)), np.atleast_1d(r)), n); T = np.gradient(pts, axis=0); s = unit(np.cross(T[0], (.31, .17, .93) if abs(unit(T[0])[2]) < .9 else (1, 0, 0))); V, C = [], []; c1 = np.asarray(col, float); c2 = c1 if col2 is None else np.asarray(col2, float)
        for i in range(n):
            t = unit(T[i]); s = unit(s - t * (s @ t)); u = np.cross(t, s); a = np.arange(seg) * 2 * math.pi / seg; V.append(pts[i] + r[i] * (np.cos(a)[:, None] * s + np.sin(a)[:, None] * u)); C.append((c1 + (c2 - c1) * i / max(1, n - 1)) * (1 + self.rng.normal(size=(seg, 1)) * noise))
        f = [(i * seg + j, i * seg + (j + 1) % seg, (i + 1) * seg + (j + 1) % seg, (i + 1) * seg + j) for i in range(n - 1) for j in range(seg)]; f += [((n - 1) * seg, (n - 1) * seg + j, (n - 1) * seg + j + 1, (n - 1) * seg + j + 1) for j in range(1, seg - 1)]
        self.mesh(np.concatenate(V), f, np.concatenate(C), rough, trans)

    def ball(self, c, r, col, squash=1.0, axis=(0, 0, 1), seg=6, rough=.7, trans=.3, noise=.08):
        F = frame(np.cross(axis, (.3, .5, .1)), axis); V, C = [], []; m = max(3, seg // 2 + 1)
        for i in range(m + 1):
            b = math.pi * i / m
            for j in range(seg): a = 2 * math.pi * j / seg; V.append(np.array([math.sin(b) * math.cos(a), math.sin(b) * math.sin(a), math.cos(b) * squash]) * r)
        V = np.array(V) @ F.T + np.asarray(c, float); f = [(i * seg + j, (i + 1) * seg + j, (i + 1) * seg + (j + 1) % seg, i * seg + (j + 1) % seg) for i in range(m) for j in range(seg)]; self.mesh(V, f, np.asarray(col, float) * (1 + self.rng.normal(size=(len(V), 1)) * noise), rough, trans)

    def petal(self, at, dir, up, length, width, col, col2=None, curl=0.0, cup=0.0, shape=(.25, .75, 1.0, .8, .25), rough=.7, trans=.8, nx=4, stripe=None, notch=0.0, var=.06):
        """strip petal; shape = half width profile (relative), col -> col2 from base to tip, stripe = colour of the mid line"""
        ny = max(4, len(shape) - 1); t = np.linspace(0, 1, ny + 1); wd = np.interp(t, np.linspace(0, 1, len(shape)), shape) * width / 2; q = np.linspace(-1, 1, nx + 1); X = wd[:, None] * q; a = curl * t[:, None]; s = t[:, None] * length * (1 - notch * (1 - np.abs(q)) * (t[:, None] > .99)); R = length / curl if abs(curl) > 1e-3 else 0
        Y, Z = (R * np.sin(a) * s / np.maximum(t[:, None] * length, 1e-9), -R * (1 - np.cos(a)) * np.ones_like(q)) if R else (s, np.zeros_like(X)); Zc = cup * X ** 2 / max(width / 2, 1e-6); P = np.stack([X, Y + Zc * np.sin(a), Z + Zc * np.cos(a)], -1).reshape(-1, 3) @ frame(dir, up).T + np.asarray(at, float)
        c = np.asarray(col, float); c2 = c if col2 is None else np.asarray(col2, float); C = c + (c2 - c) * t[:, None, None] * np.ones((1, nx + 1, 1)); C = C * (1 + self.rng.normal() * var)
        if stripe is not None: w = np.exp(-(q / .28) ** 2)[None, :, None] * .8; C = C * (1 - w) + np.asarray(stripe, float) * w
        self.mesh(P, [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i) for j in range(ny) for i in range(nx)], C.reshape(-1, 3), rough, trans)

    def blade(self, pts, width, col, col2=None, up=(0, 0, 1), taper=1.3, rough=.6, trans=.6, fold=.25, var=.10):
        """grass blade along a polyline"""
        pts = np.asarray(pts, float); n = len(pts); T = np.gradient(pts, axis=0); t = np.linspace(0, 1, n); w = width / 2 * np.minimum(1, .55 + t * 2.2) * np.maximum(1 - t ** taper, .03); V = []
        for i in range(n): F = frame(T[i], up); V += [pts[i] - F[:, 0] * w[i] + F[:, 2] * w[i] * fold, pts[i], pts[i] + F[:, 0] * w[i] + F[:, 2] * w[i] * fold]
        c = np.asarray(col, float); c2 = c if col2 is None else np.asarray(col2, float); C = np.repeat(c + (c2 - c) * t[:, None] ** 1.5, 3, 0) * (1 + self.rng.normal() * var); C[1::3] *= 1.12
        self.mesh(np.array(V), [(3 * i + j, 3 * i + j + 1, 3 * i + j + 4, 3 * i + j + 3) for i in range(n - 1) for j in (0, 1)], C, rough, trans)


# ------------------------------------------------------------------ Blender side
def _nodes(m, kind, name=None):
    nt = m.node_tree; nt.nodes.clear(); N = lambda t, **k: (lambda n: ([setattr(n, a, b) for a, b in k.items()], n)[1])(nt.nodes.new(t)); L = nt.links.new; out = N("ShaderNodeOutputMaterial"); em = N("ShaderNodeEmission"); at = N("ShaderNodeAttribute", attribute_name="tint"); geo = N("ShaderNodeNewGeometry")
    if kind == "img":
        z, RGB = leaf_image(name); h, w = z["a"].shape
        def im(k, rgba, cs):
            i = bpy.data.images.new(f"{name}_{k}", w, h, alpha=True, float_buffer=False); i.colorspace_settings.name = cs; i.alpha_mode = "CHANNEL_PACKED"; i.pixels.foreach_set((np.flipud(rgba).astype(np.float32) / 255).ravel()); i.pack(); return N("ShaderNodeTexImage", image=i, interpolation="Linear", extension="EXTEND")
        A = z["a"][..., None]; rgb = im("c", np.concatenate([RGB, A], -1), "sRGB"); nm = im("n", np.concatenate([z["n"], A * 0 + 255], -1), "Non-Color"); rt = im("r", np.stack([z["r"], z["t"], z["r"], z["r"] * 0 + 255], -1), "Non-Color")
        mul = N("ShaderNodeVectorMath", operation="MULTIPLY"); L(rgb.outputs["Color"], mul.inputs[0]); L(at.outputs["Color"], mul.inputs[1]); nn = N("ShaderNodeNormalMap"); nn.inputs["Strength"].default_value = 1.0; L(nm.outputs["Color"], nn.inputs["Color"]); nrm = nn.outputs["Normal"]; col = mul.outputs[0]
        sep = N("ShaderNodeSeparateColor"); L(rt.outputs["Color"], sep.inputs[0]); rough, trans = sep.outputs[0], sep.outputs[1]
        lum = N("ShaderNodeVectorMath", operation="DOT_PRODUCT"); L(col, lum.inputs[0]); lum.inputs[1].default_value = (.35, .5, .15); back = N("ShaderNodeVectorMath", operation="MULTIPLY_ADD"); L(lum.outputs["Value"], back.inputs[0]); back.inputs[1].default_value = (.62, .66, .56); sc = N("ShaderNodeVectorMath", operation="SCALE"); L(col, sc.inputs[0]); sc.inputs["Scale"].default_value = .55; L(sc.outputs[0], back.inputs[2])
        mx = N("ShaderNodeMix", data_type="VECTOR"); by = lambda c, k: next(q for q in c if q.identifier == k); L(geo.outputs["Backfacing"], by(mx.inputs, "Factor_Float")); L(col, by(mx.inputs, "A_Vector")); L(back.outputs[0], by(mx.inputs, "B_Vector")); col = by(mx.outputs, "Result_Vector"); alpha = rgb.outputs["Alpha"]
    else:
        col = at.outputs["Color"]; nrm = geo.outputs["Normal"]; r2 = N("ShaderNodeAttribute", attribute_name="rt"); sep = N("ShaderNodeSeparateXYZ"); L(r2.outputs["Vector"], sep.inputs[0]); rough, trans = sep.outputs[0], sep.outputs[1]; alpha = None
    # normal facing the camera (+z), packed 0..1
    sx = N("ShaderNodeSeparateXYZ"); L(nrm, sx.inputs[0]); sg = N("ShaderNodeMath", operation="SIGN"); L(sx.outputs[2], sg.inputs[0]); sc2 = N("ShaderNodeVectorMath", operation="SCALE"); L(nrm, sc2.inputs[0]); L(sg.outputs[0], sc2.inputs["Scale"]); pk = N("ShaderNodeVectorMath", operation="MULTIPLY_ADD"); L(sc2.outputs[0], pk.inputs[0]); pk.inputs[1].default_value = (.5, .5, .5); pk.inputs[2].default_value = (.5, .5, .5)
    ao = N("ShaderNodeAmbientOcclusion", samples=4); ao.label = "ao"; cb = N("ShaderNodeCombineXYZ"); L(ao.outputs["AO"], cb.inputs[0]); L(rough, cb.inputs[1]); L(trans, cb.inputs[2])
    if alpha: tr = N("ShaderNodeBsdfTransparent"); ms = N("ShaderNodeMixShader"); L(alpha, ms.inputs[0]); L(tr.outputs[0], ms.inputs[1]); L(em.outputs[0], ms.inputs[2]); L(ms.outputs[0], out.inputs[0])
    else: L(em.outputs[0], out.inputs[0])
    return {"col": col, "nrm": pk.outputs[0], "arh": cb.outputs[0], "em": em, "nt": nt, "ao": ao}


def _obj(name, P, F, mat, attrs, uv=None):
    me = bpy.data.meshes.new(name); fc = [tuple(q) if q[2] != q[3] else tuple(q[:3]) for q in F.tolist()]; me.from_pydata(P.tolist(), [], fc); me.shade_smooth()
    for k, a in attrs.items(): at = me.attributes.new(k, "FLOAT_VECTOR", "POINT"); at.data.foreach_set("vector", np.asarray(a, np.float32).ravel())
    if uv is not None:
        l = me.uv_layers.new(name="UVMap"); idx = np.empty(len(me.loops), np.int64); me.loops.foreach_get("vertex_index", idx); l.uv.foreach_set("vector", np.asarray(uv, np.float32)[idx].ravel())
    me.materials.append(mat); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); return o


def bounds(scene):
    P = np.concatenate([p for b in scene.img.values() for p in b[0]] + scene.vc[0]); return P.min(0), P.max(0)


def render(scene, window, px, ao_dist=.05, spp=(24, 24, 64)):
    """-> dict(rgb linear, a, n (-1..1), ao, r, t) of the card window"""
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; sc.render.engine = "CYCLES"; c = sc.cycles; c.device = "CPU"; c.use_denoising = False; c.use_adaptive_sampling = False; c.pixel_filter_type = "BOX"; c.max_bounces = 1; c.transparent_max_bounces = 48; sc.render.film_transparent = True; sc.view_settings.view_transform = "Raw"; sc.render.threads_mode = "FIXED"; sc.render.threads = 3
    r = sc.render; r.resolution_x, r.resolution_y = px; r.resolution_percentage = 100; r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGBA"; r.image_settings.color_depth = "16"; r.dither_intensity = 0
    x0, y0, x1, y1 = window; cam = bpy.data.cameras.new("c"); cam.type = "ORTHO"; cam.ortho_scale = max(x1 - x0, y1 - y0); o = bpy.data.objects.new("c", cam); sc.collection.objects.link(o); o.location = ((x0 + x1) / 2, (y0 + y1) / 2, 5); cam.clip_end = 20; sc.camera = o; mats = []
    if px[0] / px[1] > (x1 - x0) / (y1 - y0): cam.ortho_scale = (y1 - y0) * max(1, px[0] / px[1])
    for name, b in scene.img.items():
        m = bpy.data.materials.new(name); m.use_nodes = True; mats.append(_nodes(m, "img", name)); _obj(name, np.concatenate(b[0]), np.concatenate(b[3]), m, {"tint": np.concatenate(b[2])}, np.concatenate(b[1]))
    if scene.vc[4]: v = scene.vc; m = bpy.data.materials.new("vc"); m.use_nodes = True; mats.append(_nodes(m, "vc")); rt = np.concatenate(v[2]); _obj("vc", np.concatenate(v[0]), np.concatenate(v[3]), m, {"tint": np.concatenate(v[1]), "rt": np.c_[rt, rt[:, 0]]})
    out = {}; tmp = str(CACHE / f"_r{zlib.crc32(str((window, px, time.time())).encode())}.png")
    for k, n in zip(("col", "nrm", "arh"), spp):
        for q in mats: q["nt"].links.new(q[k], q["em"].inputs["Color"]); q["ao"].inputs["Distance"].default_value = ao_dist
        c.samples = n; r.filepath = tmp; bpy.ops.render.render(write_still=True); im = cv2.imread(tmp, cv2.IMREAD_UNCHANGED).astype(np.float32) / 65535; out[k] = im[..., [2, 1, 0]]; out["a_" + k] = im[..., 3]
    Path(tmp).unlink(missing_ok=True); return {"rgb": out["col"], "a": out["a_col"], "n": out["nrm"] * 2 - 1, "ao": out["arh"][..., 0], "r": out["arh"][..., 1], "t": out["arh"][..., 2]}
