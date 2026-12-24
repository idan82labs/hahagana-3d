"""Distance level (LOD2, <= 120 triangles): the full plant is photographed from two sides and from above into reserved atlas cells, then rebuilt as
3 crossed tight cards + a domed top card with outward normals.  Clipped forms, trailing plants and lawn use the ordinary cells instead.
usage: python3 lod2.py [id …]   (needs atlas.py compose first, run atlas.py compose again afterwards)"""
import sys
import bake
from kit import *
from views import VIEWS

IMP = CACHE / "imp"; IMP.mkdir(exist_ok=True)
MATS = json.loads((ROOT / "data/materials.json").read_text())


def photo(lod, view, win, px, ao_mix=.75):
    """orthographic picture of a plant. view = angle in degrees around z (0 = looking along +y) or 'top'"""
    import bpy, cv2, time
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; sc.render.engine = "CYCLES"; c = sc.cycles; c.device = "CPU"; c.use_denoising = False; c.use_adaptive_sampling = False; c.pixel_filter_type = "BOX"; c.max_bounces = 1; c.transparent_max_bounces = 128; sc.render.film_transparent = True; sc.view_settings.view_transform = "Raw"; sc.render.threads_mode = "FIXED"; sc.render.threads = 3
    r = sc.render; r.resolution_x, r.resolution_y = px[0] * 2, px[1] * 2; r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGBA"; r.image_settings.color_depth = "16"; r.dither_intensity = 0
    if view == "top": M = np.eye(3)
    else: a = math.radians(view); s = np.array([math.cos(a), math.sin(a), 0]); M = np.stack([s, UP, np.cross(s, UP)])      # rows: picture x, picture y, towards the camera
    im = {}
    for k in ("albedo", "normal", "arh"): i = bpy.data.images.load(str(CACHE / "atlas" / f"{k}.png")); i.colorspace_settings.name = "sRGB" if k == "albedo" else "Non-Color"; i.alpha_mode = "CHANNEL_PACKED"; im[k] = i
    outs = []
    for name, (P, N, U, C, W, F) in lod.items():
        fol = name.startswith("fol_"); m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); L = nt.links.new
        def nd(t, **k):
            n = nt.nodes.new(t)
            for a, b in k.items(): setattr(n, a, b)
            return n
        out, em, tint, ao, geo = nd("ShaderNodeOutputMaterial"), nd("ShaderNodeEmission"), nd("ShaderNodeAttribute", attribute_name="tint"), nd("ShaderNodeAttribute", attribute_name="occ"), nd("ShaderNodeNewGeometry"); mul = nd("ShaderNodeVectorMath", operation="MULTIPLY"); L(tint.outputs["Color"], mul.inputs[1]); mul2 = nd("ShaderNodeVectorMath", operation="SCALE"); mr = nd("ShaderNodeMath", operation="MULTIPLY_ADD"); mr.inputs[1].default_value = ao_mix; mr.inputs[2].default_value = 1 - ao_mix; L(ao.outputs["Fac"], mr.inputs[0]); L(mul.outputs[0], mul2.inputs[0]); L(mr.outputs[0], mul2.inputs["Scale"])
        cb = nd("ShaderNodeCombineXYZ")
        if fol:
            t = {k: nd("ShaderNodeTexImage", image=im[k], interpolation="Linear") for k in im}; L(t["albedo"].outputs["Color"], mul.inputs[0]); s2 = nd("ShaderNodeSeparateColor"); L(t["arh"].outputs["Color"], s2.inputs[0]); cb.inputs[0].default_value = 1; L(s2.outputs[1], cb.inputs[1]); L(s2.outputs[2], cb.inputs[2]); nm = nd("ShaderNodeNormalMap"); L(t["normal"].outputs["Color"], nm.inputs["Color"]); nrm = nm.outputs["Normal"]; tr = nd("ShaderNodeBsdfTransparent"); th = nd("ShaderNodeMath", operation="GREATER_THAN"); th.inputs[1].default_value = .5; L(t["albedo"].outputs["Alpha"], th.inputs[0]); mx = nd("ShaderNodeMixShader"); L(th.outputs[0], mx.inputs[0]); L(tr.outputs[0], mx.inputs[1]); L(em.outputs[0], mx.inputs[2]); L(mx.outputs[0], out.inputs[0])
        else: d = MATS.get(name, {}); col = srgb2lin(hexrgb(d.get("color", "#888888"))); mul.inputs[0].default_value = tuple(float(v) for v in col); cb.inputs[0].default_value = 1; cb.inputs[1].default_value = d.get("rough", .7); nrm = geo.outputs["Normal"]; L(em.outputs[0], out.inputs[0])
        rows = []
        for i in range(3): dt = nd("ShaderNodeVectorMath", operation="DOT_PRODUCT"); L(nrm, dt.inputs[0]); dt.inputs[1].default_value = tuple(np.eye(3)[i]); rows.append(dt)
        q = nd("ShaderNodeCombineXYZ"); [L(rows[i].outputs["Value"], q.inputs[i]) for i in range(3)]; sg = nd("ShaderNodeMath", operation="SIGN"); L(rows[2].outputs["Value"], sg.inputs[0]); fl = nd("ShaderNodeVectorMath", operation="SCALE"); L(q.outputs[0], fl.inputs[0]); L(sg.outputs[0], fl.inputs["Scale"]); pk = nd("ShaderNodeVectorMath", operation="MULTIPLY_ADD"); L(fl.outputs[0], pk.inputs[0]); pk.inputs[1].default_value = pk.inputs[2].default_value = (.5, .5, .5)
        X = P @ M.T if view != "top" else P; o = bake._obj(name, X, np.c_[F, F[:, 2]], m, {"tint": C[:, :3]}, U); at = o.data.attributes.new("occ", "FLOAT", "POINT"); at.data.foreach_set("value", C[:, 3].astype(np.float32)); outs.append((nt, em, mul2.outputs[0], pk.outputs[0], cb.outputs[0]))
    x0, y0, x1, y1 = win; cam = bpy.data.cameras.new("c"); cam.type = "ORTHO"; cam.ortho_scale = max(x1 - x0, y1 - y0); ob = bpy.data.objects.new("c", cam); sc.collection.objects.link(ob); ob.location = ((x0 + x1) / 2, (y0 + y1) / 2, 20); cam.clip_end = 60; sc.camera = ob; res = []; tmp = str(CACHE / f"_v{zlib.crc32(str((time.time(), px)).encode())}.png")
    for k, n in ((2, 24), (3, 16), (4, 8)):
        for o in outs: o[0].links.new(o[k], o[1].inputs["Color"])
        c.samples = n; r.filepath = tmp; bpy.ops.render.render(write_still=True); a = cv2.imread(tmp, cv2.IMREAD_UNCHANGED).astype(np.float32) / 65535; res.append(a[..., [2, 1, 0, 3]])
    Path(tmp).unlink(missing_ok=True); w = res[0][..., 3:]; rs = lambda x: cv2.resize(x, px, interpolation=cv2.INTER_AREA); A = rs(w[..., 0]); dv = np.maximum(A, 1e-4)[..., None]; f = lambda i: rs(res[i][..., :3] * w) / dv; return f(0), A, f(1) * 2 - 1, f(2)


def extent(lod, view):
    P = np.concatenate([a[0] for n, a in lod.items() if n.startswith("fol_")]); return P


def views_of(id, lod):
    """photographs + windows -> IMP/<id>_*.npz"""
    from leaves import bleed
    fol = {k: v for k, v in lod.items() if k.startswith("fol_")}; P = np.concatenate([a[0] for a in fol.values()])
    for n, px in VIEWS.items():
        if not n.startswith(id + "_") or n[len(id) + 1:] not in ("s0", "s1", "t"): continue
        k = n[len(id) + 1:]; v = {"s0": 0, "s1": 90, "t": "top"}[k]
        if v == "top": X, Y = P[:, 0], P[:, 1]
        else: a = math.radians(v); X, Y = P[:, 0] * math.cos(a) + P[:, 1] * math.sin(a), P[:, 2]
        lo, hi = np.array([X.min(), Y.min() if v == "top" else max(0, Y.min()) if Y.min() > -.05 else Y.min()]), np.array([X.max(), Y.max()]); e = (hi - lo) * .01; lo, hi = lo - e * [1, v == "top"], hi + e; asp = px[0] / px[1]; w, h = hi - lo
        if w / h < asp: g = h * asp - w; lo[0] -= g / 2; hi[0] += g / 2
        else: hi[1] += w / asp - h
        rgb, A, N, Q = photo(fol, v, (*lo, *hi), px); N = N * np.array([.55, .55, 1]) + np.array([0, 0, .35]); N = N / np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-6); A = np.clip(A * 1.35, 0, 1)         # keep the outline as full as the plant: thin parts survive the alpha test
        u8 = lambda x: (np.clip(x, 0, 1) * 255 + .5).astype(np.uint8); np.savez_compressed(IMP / f"{n}.npz", rgb=u8(lin2srgb(np.clip(bleed(rgb, A), 0, 1))), a=u8(A), n=u8(bleed(N, A) * .5 + .5), ao=np.full(A.shape, 255, np.uint8), r=u8(bleed(Q[..., 1:2], A)[..., 0]), t=u8(bleed(Q[..., 2:3], A)[..., 0]), window=np.array([*lo, *hi])); print(" ", n, px, f"cover {float((A > .5).mean()):.2f}", flush=True)


# ------------------------------------------------------------------ geometry of the distance level
def mound(id, d, lod0, n=3, k=3, top=True, ao=(.62, 1.0), dome=(.30, .62)):
    P0 = np.concatenate([a[0] for m, a in lod0.items() if m.startswith("fol_")]); lo, hi = np.percentile(P0, 1, 0), np.percentile(P0, 99.5, 0); c = (lo + hi) / 2; r = (hi - lo) / 2; H = hi[2]; mat = max((m for m in lod0 if m.startswith("fol_")), key=lambda m: len(lod0[m][5])); p = Plant(mat, (c[0], c[1], .25 * H), (max(r[0], .05), max(r[1], .05), .8 * H), .92, hmax=H, wind=d.get("far_wind", (.0, .55))); W0 = np.concatenate([a[4] for m, a in lod0.items() if m.startswith("fol_")])[:, 0]; hh = P0[:, 2] / H; wt = float(np.percentile(W0[hh > .8], 60)) if (hh > .8).any() else .2; p.wind = (0, wt)
    for i in range(n):
        a = math.pi * i / n; s = f"{id}_s{i % 2}"
        if s not in LAY or not LAY[s].get("win"): continue
        x = np.array([math.cos(a), math.sin(a), 0]); p.card(s, (c[0] * (1 - abs(x[0])) * 0, 0, 0), UP, np.cross(x, UP), 1.0, k, cols=2, ph=.37 * i, ao=None, ybase=None); C = p.mesh().C[-1]; z = p.mesh().P[-1][:, 2]; C[:, 3] = ao[0] + (ao[1] - ao[0]) * smoothstep(0, .7 * H, z)
    t = f"{id}_t"
    if top and t in LAY and LAY[t].get("win"):
        x0, y0, x1, y1 = LAY[t]["win"]; g = 4; u, v = np.meshgrid(np.linspace(0, 1, g + 1), np.linspace(0, 1, g + 1)); al = alpha(t) > .3; ys, xs = np.where(al); hh, ww = al.shape; X = x0 + (xs.min() + (xs.max() - xs.min()) * u) / ww * (x1 - x0); Y = y1 - (ys.min() + (ys.max() - ys.min()) * (1 - v)) / hh * (y1 - y0); q = np.minimum(1, ((X - c[0]) / r[0]) ** 2 + ((Y - c[1]) / r[1]) ** 2); Z = H * (dome[0] + dome[1] * np.sqrt(1 - q * .92)); Pp = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1); F = grid_faces(g, g); a_ = al[ys.min():ys.max() + 1, xs.min():xs.max() + 1]; keep = []
        for j, f in enumerate(F):
            i0, j0 = (j // 2) % g, (j // 2) // g; bl = a_[int((1 - (j0 + 1) / g) * a_.shape[0]):int((1 - j0 / g) * a_.shape[0]) + 1, int(i0 / g * a_.shape[1]):int((i0 + 1) / g * a_.shape[1]) + 1]
            if bl.mean() > .03: keep.append(f)
        p.mesh().add(Pp, p.outward(Pp) * .6 + UP * .4, uvmap(t, X.ravel(), Y.ravel()), np.r_[1, 1, 1, 1.0], np.c_[p.sway(Pp), np.full(len(Pp), .5)], keep)
    ground(p, 0.0); return p


def ground(p, z):
    for m in p.m.values():
        for P in m.P: P[:, 2] = np.maximum(P[:, 2], z)


def far(id, d, lod0):
    """LOD2 for a plant"""
    k = d.get("far")
    if callable(k): p = k(lod0)
    else: p = mound(d.get("lod2") or id, d, lod0, **(k or {})) if not d.get("lod2") else scaled(d["lod2"], d, lod0)
    ps = p if isinstance(p, list) else [p]; normalise_tint(ps); return merge(ps)


def scaled(src, d, lod0):
    """small sister plant: distance view of the big one, scaled to its box"""
    import outdoor
    big = outdoor.PLANTS[src]; P = np.concatenate([a[0] for a in lod0.values()]); q = merge([big["f"](1)]); p = mound(src, big, q); B = np.concatenate([a[0] for a in q.values()]); s = (np.percentile(P, 99, 0) - np.percentile(P, 1, 0)) / (np.percentile(B, 99, 0) - np.percentile(B, 1, 0))
    for m in p.m.values():
        for V in m.P: V *= s
    return p


def main(ids):
    import outdoor, indoor
    for id, d in [*outdoor.PLANTS.items(), *indoor.PLANTS.items()]:
        if (ids and id not in ids) or not any(n.startswith(id + "_s") for n in VIEWS): continue
        P = d["f"](0); normalise_tint([P]); print(id, flush=True); views_of(id, merge([P]))


if __name__ == "__main__": main(sys.argv[1:])
