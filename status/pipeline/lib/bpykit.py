"""Helpers for modelling assets with the `bpy` module (Blender 5.3) and exporting them by CONTRACT.md section 4.

    from bpykit import *            # sys.path must contain status/pipeline/lib
    reset()
    top = box("top", (0,0,.72), (1.6,.8,.025), "laminate_white", bevel=.003)   # centre-xy, z = underside
    leg = cylinder("leg", (.7,.3,0), .02, .72, "metal_black")
    export_asset("desk_bench", lods=(1, .35, .08))     # -> assets/furniture/desk_bench.glb with nodes LOD0..LOD2

Metres, z up, front = +y. UV0 is box-projected in metres (`uv_box`), curved shapes may call `uv_box(obj)` too or keep their own metric UVs.
Every object must have material(s) made with `mat(id)`; ids come from data/materials.json.
"""
import json, math, os, sys
from pathlib import Path
import bpy, bmesh
from mathutils import Vector, Matrix

ROOT = Path(__file__).resolve().parents[2]
_M = json.loads((ROOT / "data/materials.json").read_text())


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _srgb(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]


def mat(name):
    m = bpy.data.materials.get(name)
    if m: return m
    if name not in _M: print("WARNING unknown material id:", name, file=sys.stderr)
    d = _M.get(name, {"color": "#ff00ff"}); m = bpy.data.materials.new(name)
    if m.node_tree is None: m.use_nodes = True
    b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if b:
        b.inputs["Base Color"].default_value = (*_srgb(d.get("color", "#cccccc")), 1)
        b.inputs["Roughness"].default_value = d.get("rough", .7); b.inputs["Metallic"].default_value = d.get("metal", 0)
    return m


def link(name, mesh, material=None):
    o = bpy.data.objects.new(name, mesh); bpy.context.scene.collection.objects.link(o)
    for x in ([material] if isinstance(material, str) else material or []): o.data.materials.append(mat(x))
    return o


def apply_mods(o):
    """evaluate modifiers into real mesh data"""
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    o.modifiers.clear(); o.data = me; return o


def smooth(o, angle=35):
    """smooth shading with sharp edges above `angle` degrees"""
    me = o.data; me.shade_smooth(); bm = bmesh.new(); bm.from_mesh(me)
    for e in bm.edges: e.smooth = len(e.link_faces) == 2 and e.calc_face_angle(0) < math.radians(angle)
    bm.to_mesh(me); bm.free(); return o


def bevel(o, width, segments=2, angle=30, weighted=True):
    b = o.modifiers.new("b", "BEVEL"); b.width = width; b.segments = segments; b.limit_method = "ANGLE"; b.angle_limit = math.radians(angle); b.harden_normals = False
    apply_mods(o); smooth(o, 50)
    if weighted: w = o.modifiers.new("w", "WEIGHTED_NORMAL"); w.keep_sharp = True; apply_mods(o)
    return o


def subsurf(o, levels=2):
    s = o.modifiers.new("s", "SUBSURF"); s.levels = levels; s.render_levels = levels; apply_mods(o); o.data.shade_smooth(); return o


def uv_box(o, scale=1.0):
    """per-face dominant-axis projection, 1 uv = 1 m (object space)"""
    me = o.data; uv = me.uv_layers.active or me.uv_layers.new(name="UVMap"); co = me.vertices
    for p in me.polygons:
        n = p.normal; k = max(range(3), key=lambda i: abs(n[i]))
        for li in p.loop_indices:
            v = co[me.loops[li].vertex_index].co
            q = (v.y, v.z) if k == 0 else (v.x, v.z) if k == 1 else (v.x, v.y)
            uv.data[li].uv = (q[0] * scale, q[1] * scale)
    return o


def box(name, c, size, material, bevel_w=0.004, segments=2, rot=0.0):
    """c = (x, y, z of the underside); size = (sx, sy, sz)"""
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bmesh.ops.scale(bm, vec=size, verts=bm.verts); bmesh.ops.translate(bm, vec=(0, 0, size[2] / 2), verts=bm.verts)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); o = link(name, me, material)
    if bevel_w: bevel(o, min(bevel_w, min(size) * .45), segments)
    uv_box(o); o.data.transform(Matrix.Translation(c) @ Matrix.Rotation(math.radians(rot), 4, "Z")); return o


def cylinder(name, c, r, h, material, seg=24, r2=None, bevel_w=0.0, axis="Z"):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=h); bmesh.ops.translate(bm, vec=(0, 0, h / 2), verts=bm.verts)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); o = link(name, me, material); smooth(o, 40)
    if bevel_w: bevel(o, bevel_w, 2)
    uv_box(o)
    if axis == "X": o.data.transform(Matrix.Rotation(math.pi / 2, 4, "Y"))
    if axis == "Y": o.data.transform(Matrix.Rotation(-math.pi / 2, 4, "X"))
    o.data.transform(Matrix.Translation(c)); return o


def tube(name, pts, r, material, seg=10, cyclic=False, bezier=False):
    """round bar through 3-D points"""
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = max(1, seg // 4 - 1); cu.use_fill_caps = True; cu.resolution_u = 8
    if bezier:
        s = cu.splines.new("BEZIER"); s.bezier_points.add(len(pts) - 1)
        for p, q in zip(s.bezier_points, pts): p.co = q; p.handle_left_type = p.handle_right_type = "AUTO"
    else:
        s = cu.splines.new("POLY"); s.points.add(len(pts) - 1)
        for p, q in zip(s.points, pts): p.co = (*q, 1)
    s.use_cyclic_u = cyclic; t = bpy.data.objects.new(name, cu); bpy.context.scene.collection.objects.link(t); dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(t.evaluated_get(dg)); bpy.data.objects.remove(t); me.materials.clear(); o = link(name, me, material); smooth(o, 60); uv_box(o); return o


def join(objs, name):
    """merge objects (keeps materials, UVs, normals)"""
    objs = [o for o in objs if o]; bpy.ops.object.select_all(action="DESELECT") if bpy.context.object else None
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]; bpy.ops.object.join(); o = bpy.context.view_layer.objects.active; o.name = name; o.data.name = name; return o


def tri_count(o):
    o.data.calc_loop_triangles(); return len(o.data.loop_triangles)


def export_asset(asset_id, lods=(1, .35, .08), out_dir="assets/furniture", lod_objects=None, keep_uv_names=False):
    """Join everything in the scene into LOD0, make LOD1/2 by decimation (or take hand-made `lod_objects`), export GLB. Returns triangle counts."""
    if lod_objects is None:
        base = join([o for o in bpy.context.scene.objects if o.type == "MESH"], "LOD0"); lod_objects = [base]
        for i, f in enumerate(lods[1:], 1):
            o = base.copy(); o.data = base.data.copy(); o.name = f"LOD{i}"; bpy.context.scene.collection.objects.link(o)
            d = o.modifiers.new("d", "DECIMATE"); d.ratio = f; apply_mods(o); lod_objects.append(o)
    for i, o in enumerate(lod_objects):
        o.name = f"LOD{i}"; o.data.name = f"{asset_id}_LOD{i}"
        for k, l in enumerate(list(o.data.uv_layers)): l.name = f"UVMap{'' if k == 0 else k}"
    out = ROOT / out_dir / f"{asset_id}.glb"; out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", export_yup=True, export_apply=True, export_texcoords=True, export_normals=True, export_materials="EXPORT", export_image_format="NONE", export_animations=False, export_attributes=True, export_vertex_color="NONE" if not any(o.data.color_attributes for o in lod_objects) else "ACTIVE")
    n = [tri_count(o) for o in lod_objects]; print(f"{asset_id}: tris {n}, {out.stat().st_size / 1024:.0f} kB"); return n
