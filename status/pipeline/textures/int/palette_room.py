#!/usr/bin/env python3
"""Judge the four palettes: one small day-lit office corner per palette, path traced with the real maps (work PNGs written by make.py).
usage: status/tools/heavy python3 status/pipeline/textures/int/palette_room.py --out /dir [--spp 48] [--w 960] [--only oak,sand]"""
import json, math, os, sys
from pathlib import Path
import bpy, bmesh
from mathutils import Vector
ROOT = Path(__file__).resolve().parents[3]; SCR = Path(os.environ.get("SCRATCH", "/tmp/claude-0/s/725425805060/scratchpad")); WORK = SCR / "textures_int/work"
A = {k[2:]: v for k, v in zip(sys.argv[1:], sys.argv[2:] + [""]) if k.startswith("--")}
MATS = json.loads((ROOT / "data/materials.d/textures_int.json").read_text()); PAL = json.loads((ROOT / "data/palettes.json").read_text())
lin = lambda h: [((c / 12.92) if c <= .04045 else ((c + .055) / 1.055) ** 2.4) for c in (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))] + [1]


def material(id):
    d = MATS[id]; m = bpy.data.materials.get(id)
    if m: return m
    m = bpy.data.materials.new(id); m.use_nodes = True; t = m.node_tree; N, L = t.nodes, t.links; b = N["Principled BSDF"]; col = lin(d["color"]); I = b.inputs
    I["Metallic"].default_value = d["metal"]; I["Specular IOR Level"].default_value = d["spec"]; I["Coat Weight"].default_value = d["coat"]; I["Coat Roughness"].default_value = d["coatRough"]; I["Sheen Weight"].default_value = d["sheen"] * .5; I["Sheen Roughness"].default_value = .45; I["Anisotropic"].default_value = d.get("aniso", 0) * .8
    def img(k, cs):
        n = N.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(str(WORK / f"{d['set']}_{k}.png"), check_existing=True); n.image.colorspace_settings.name = cs; L.new(mp.outputs[0], n.inputs[0]); return n
    uv = N.new("ShaderNodeUVMap"); uv.uv_map = "UV"; mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / d["tile"],) * 3; L.new(uv.outputs[0], mp.inputs[0]); a, n, o = img("albedo", "sRGB"), img("normal", "Non-Color"), img("arh", "Non-Color"); sp = N.new("ShaderNodeSeparateColor"); L.new(o.outputs[0], sp.inputs[0])
    mul = N.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs[0].default_value = 1; L.new(a.outputs[0], mul.inputs[6]); mul.inputs[7].default_value = col; occ = N.new("ShaderNodeMix"); occ.data_type = "RGBA"; occ.blend_type = "MULTIPLY"; occ.inputs[0].default_value = .7; L.new(mul.outputs[2], occ.inputs[6]); L.new(sp.outputs[0], occ.inputs[7]); L.new(occ.outputs[2], I["Base Color"])
    r = N.new("ShaderNodeMath"); r.operation = "MULTIPLY"; r.inputs[1].default_value = 2 * d["rough"]; r.use_clamp = True; L.new(sp.outputs[1], r.inputs[0]); L.new(r.outputs[0], I["Roughness"]); nm = N.new("ShaderNodeNormalMap"); nm.uv_map = "UV"; nm.inputs["Strength"].default_value = d["normal"]; L.new(n.outputs[0], nm.inputs["Color"]); L.new(nm.outputs[0], I["Normal"]); return m


def box(c, s, mat, bev=.003, grain=None, seg=2, soft=0, rz=0):
    """box with metric UVs (u, v) and the v axis along `grain` (x, y, z)"""
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); [setattr(v, "co", Vector((v.co.x * s[0], v.co.y * s[1], v.co.z * s[2]))) for v in bm.verts]
    if bev: bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bev, min(s) * .45), segments=seg, profile=.5, affect="EDGES", clamp_overlap=True)
    uv = bm.loops.layers.uv.new("UV"); g = "xyz".index(grain) if grain else None; off = (hash(tuple(c)) % 997) / 997 * 3 if grain else 0
    for f in bm.faces:
        k = max(range(3), key=lambda i: abs(f.normal[i])); a, b = [(1, 2), (0, 2), (0, 1)][k]
        if g is not None and g != k and a == g: a, b = b, a
        for l in f.loops: p = l.vert.co + Vector(c); l[uv].uv = (p[a] + off, p[b] + off * .7)
        f.smooth = True
    me = bpy.data.meshes.new("b"); bm.to_mesh(me); bm.free(); ob = bpy.data.objects.new("b", me); ob.location = c; ob.rotation_euler[2] = math.radians(rz); bpy.context.scene.collection.objects.link(ob); me.materials.append(material(mat)); w = ob.modifiers.new("w", "WEIGHTED_NORMAL"); w.keep_sharp = False
    return ob


def cyl(p, q, r, mat):
    p, q = Vector(p), Vector(q); bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=r, depth=(q - p).length, location=(p + q) / 2); o = bpy.context.object; o.rotation_euler = (q - p).to_track_quat("Z", "Y").to_euler(); u = o.data.uv_layers[0]; u.name = "UV"
    for l in u.data: l.uv = (l.uv[0] * 6.283 * r, l.uv[1] * (q - p).length)
    o.data.materials.append(material(mat)); o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons)); return o


def area(loc, look, w, h, e, col): d = bpy.data.lights.new("a", "AREA"); d.shape = "RECTANGLE"; d.size, d.size_y, d.energy, d.color = w, h, e, col; o = bpy.data.objects.new("a", d); o.location = loc; o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); bpy.context.scene.collection.objects.link(o)


def desk(x, y, top, side, legs, scr, chair):
    box((x, y, .725), (1.6, .8, .03), top, .003, "x"); [cyl((x + a * .72, y + b * .33, 0), (x + a * .72, y + b * .33, .71), .018, legs) for a in (-1, 1) for b in (-1, 1)]; [box((x, y + b * .33, .69), (1.42, .04, .04), legs, .002) for b in (-1, 1)]
    box((x + .5, y + .05, .33), (.42, .56, .56), side, .003); [box((x + .5, y - .236, .15 + i * .185), (.40, .018, .175), side, .002) for i in range(3)]; box((x, y + .42, .93), (1.6, .03, .42), scr, .012, seg=3)
    box((x - .15, y - .62, .47), (.50, .48, .08), chair, .035, seg=4); box((x - .15, y - .86, .82), (.46, .06, .50), chair, .028, seg=4); cyl((x - .15, y - .62, .06), (x - .15, y - .62, .44), .03, legs); [box((x - .15, y - .62, .05), (.62, .05, .035), legs, .01, rz=r) for r in (0, 72, 144)]


def room(name, out):
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; P = PAL[name]; felt = P["by_id"]["acoustic_felt"]
    box((0, 0, -.05), (9, 8, .1), P["floor"], 0); box((0, 3.05, 1.5), (9, .1, 3), "plaster_white", 0); box((1.55, 2.985, 1.5), (3.1, .03, 3), P["accent"], 0); box((4.55, 0, 1.5), (.1, 8, 3), "paint_warm", 0); box((0, 0, 3.05), (9, 8, .1), "ceiling_acoustic", 0); box((0, 2.975, .04), (9, .02, .08), "skirting", .002)
    box((-1.35, 2.98, 1.05), (.92, .05, 2.1), P["wood"], .002, "z"); cyl((-1.02, 2.93, 1.02), (-1.02, 2.93, 1.22), .009, "steel_brushed")                                                  # door
    box((3.65, 2.72, .42), (1.7, .5, .84), P["laminate"], .003); [box((3.65 + (i - 1) * .56, 2.46, .45), (.55, .018, .74), P["laminate"] if i != 1 else P["wood"], .002, "z") for i in range(3)]; box((3.65, 2.72, .855), (1.74, .54, .03), P["wood"], .003, "x")   # credenza
    desk(.45, 1.15, P["wood"], P["laminate"], P["metal"], felt, P["fabric_a"]); desk(2.45, 1.15, P["laminate"], P["laminate"], P["metal"], felt, P["fabric_a"])
    x, y = -1.75, .55                                                                                                                                             # lounge seat
    box((x, y, .20), (.98, .90, .06), P["wood"], .004, "x"); [cyl((x + a * .42, y + b * .38, 0), (x + a * .42, y + b * .38, .18), .016, P["metal"]) for a in (-1, 1) for b in (-1, 1)]; box((x, y - .02, .34), (.70, .80, .20), P["fabric_a"], .05, seg=5); box((x, y + .36, .60), (.96, .20, .52), P["fabric_a"], .06, seg=5); [box((x + a * .42, y - .04, .42), (.15, .86, .34), P["fabric_a"], .05, seg=5) for a in (-1, 1)]
    c = box((x + .10, y + .16, .60), (.44, .15, .40), P["fabric_b"], .065, seg=6, rz=8); c.rotation_euler[0] = -.35; box((-.72, -.12, .42), (.46, .46, .025), P["wood"], .01, "x"); cyl((-.72, -.12, .02), (-.72, -.12, .41), .016, P["metal"]); box((-.72, -.12, .012), (.32, .32, .014), P["metal"], .005)
    area((-3.9, -.6, 1.7), (.3, .8, .7), 4.2, 2.4, 330, (.86, .93, 1)); area((-.5, -3.6, 1.8), (.6, 1.5, .8), 5, 2.0, 95, (1, .96, .9)); [area((a, b, 2.98), (a, b, 0), 1.2, .3, 24, (1, .91, .80)) for a in (-1.2, 1.5) for b in (.3, 2.0)]
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.75, .85, 1, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .25; box((-4.55, 0, 2.95), (.1, 8, .2), "plaster_white", 0)
    cam = bpy.data.cameras.new("c"); o = bpy.data.objects.new("c", cam); sc.collection.objects.link(o); sc.camera = o; o.location = (-1.55, -3.35, 1.52); o.rotation_euler = (Vector((.62, 1.6, .82)) - o.location).to_track_quat("-Z", "Y").to_euler(); cam.angle = math.radians(62); cam.clip_start = .05
    W = int(A.get("w", 960)); sc.render.engine = "CYCLES"; sc.cycles.samples = int(A.get("spp", 48)); sc.cycles.use_denoising = True; sc.cycles.max_bounces = 6; sc.cycles.device = "CPU"; sc.render.threads_mode = "FIXED"; sc.render.threads = int(os.environ.get("JOBS", 2)); sc.render.resolution_x, sc.render.resolution_y = W, int(W * .62); sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"; sc.view_settings.exposure = .15
    sc.render.filepath = str(Path(out) / f"palette_{name}.png"); bpy.ops.render.render(write_still=True); print(sc.render.filepath, flush=True)


if __name__ == "__main__":
    out = A.get("out", str(SCR / "textures_int/palettes")); Path(out).mkdir(parents=True, exist_ok=True)
    for n in (A["only"].split(",") if A.get("only") else PAL): room(n, out)
