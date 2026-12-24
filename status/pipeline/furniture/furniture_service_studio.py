"""QA only: path-traced studio shots of furniture GLBs (Cycles, CPU) with the colours of data/materials.json.
usage: furniture_service_studio.py out.png a.glb[,b.glb] [--dir x,y,z] [--look x,y,z --cam x,y,z] [--off "x,y,z;..."] [--fov 35] [--w 960 --h 640] [--spp 48] [--wall y] [--ceil z] [--lod 0] [--ev 0]"""
import json, math, sys
from pathlib import Path
import bpy
from mathutils import Vector
ROOT = Path(__file__).resolve().parents[2]
a = sys.argv[1:]; opt = {a[i][2:]: a[i + 1] for i in range(len(a)) if a[i].startswith("--")}; pos = [v for i, v in enumerate(a) if not v.startswith("--") and (i == 0 or not a[i - 1].startswith("--"))]
M = json.loads((ROOT / "data/materials.json").read_text()); vec = lambda s: Vector([float(v) for v in s.split(",")])
bpy.ops.wm.read_factory_settings(use_empty=True); S = bpy.context.scene; S.render.engine = "CYCLES"; S.cycles.device = "CPU"
lin = lambda h: [(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4) for x in (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))]
def mat(m):
    d = M.get(m.name.split(".")[0], {"color": "#ff00ff"}); m.use_nodes = True; b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); I = b.inputs
    I["Base Color"].default_value = (*lin(d["color"]), 1); I["Roughness"].default_value = max(.03, d.get("rough", .7)); I["Metallic"].default_value = d.get("metal", 0); I["Coat Weight"].default_value = d.get("coat", 0); I["Sheen Weight"].default_value = d.get("sheen", 0) * .4
    if d.get("glass"): I["Alpha"].default_value = .22; I["Roughness"].default_value = .02
    if d.get("emit"): I["Emission Color"].default_value = (*lin(d["emit"]["color"]), 1); I["Emission Strength"].default_value = min(12, d["emit"]["knits"] * 1.6)
lod = opt.get("lod", "0"); objs = []; offs = opt.get("off", "").split(";")
for i, g in enumerate(pos[1].split(",")):
    bpy.ops.import_scene.gltf(filepath=g); new = list(bpy.context.selected_objects)
    for o in new:
        if o.name.split(".")[0] in ("LOD0", "LOD1", "LOD2") and not o.name.startswith("LOD" + lod): bpy.data.objects.remove(o); continue
        if i < len(offs) and offs[i]: o.location += vec(offs[i])
        if o.type == "MESH": objs.append(o)
for m in bpy.data.materials: mat(m)
bpy.context.view_layer.update(); P = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]; lo = Vector([min(p[k] for p in P) for k in range(3)]); hi = Vector([max(p[k] for p in P) for k in range(3)]); c = (lo + hi) / 2; R = (hi - lo).length / 2
def plane(size, loc, rot, col, name):
    bpy.ops.mesh.primitive_plane_add(size=size, location=loc, rotation=rot); o = bpy.context.object; m = bpy.data.materials.new(name); m.use_nodes = True; b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = .55; o.data.materials.append(m)
if "ceil" in opt: plane(30, (c.x, c.y, float(opt["ceil"])), (math.pi, 0, 0), (.8, .79, .77), "ceil"); plane(30, (c.x, c.y, float(opt["ceil"]) - 2.9), (0, 0, 0), (.42, .4, .38), "floor")
elif "nofloor" not in opt: plane(30, (c.x, c.y, min(0, lo.z) - .0005), (0, 0, 0), (.42, .4, .38), "floor")
if "wall" in opt: y = float(opt["wall"]); plane(30, (c.x, y, 0), (math.pi / 2, 0, math.pi if y < c.y else 0), (.72, .7, .67), "wall")
w = bpy.data.worlds.new("w"); S.world = w; w.use_nodes = True; bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs[0].default_value = (.75, .85, 1, 1); bg.inputs[1].default_value = .35
d = (vec(opt["dir"]) if "dir" in opt else Vector((.7, .8, .45))).normalized(); fov = math.radians(float(opt.get("fov", 35))); W, H = int(opt.get("w", 960)), int(opt.get("h", 640))
look = vec(opt["look"]) if "look" in opt else c; vf = 2 * math.atan(math.tan(fov / 2) * min(1, H / W)); eye = vec(opt["cam"]) if "cam" in opt else c + d * (R / math.sin(vf / 2) * 1.02)
if "cam" in opt: d = (eye - look).normalized()
def area(p, size, e, col=(1, 1, 1)):
    l = bpy.data.lights.new("a", "AREA"); l.energy = e; l.size = size; l.color = col; o = bpy.data.objects.new("a", l); S.collection.objects.link(o); o.location = p; o.rotation_euler = (look - Vector(p)).to_track_quat("-Z", "Y").to_euler()
side = Vector((-d.y, d.x, 0)).normalized(); K = max(R, .25); up = Vector((0, 0, 1)); lz = -1 if "ceil" in opt else 1
area(look + side * K * 2.2 + d * K * 1.2 + up * K * 2.4 * lz, K * 1.6, 95 * K * K, (1, .95, .88)); area(look - side * K * 2.8 + d * K * .8 + up * K * 1.0 * lz, K * 2.2, 45 * K * K, (.9, .95, 1)); area(look - d * K * 2 + up * K * 3 * lz, K * 1.4, 40 * K * K) if "wall" not in opt else None
cd = bpy.data.cameras.new("c"); cam = bpy.data.objects.new("c", cd); S.collection.objects.link(cam); S.camera = cam; cam.location = eye; cam.rotation_euler = (look - eye).to_track_quat("-Z", "Y").to_euler(); cd.lens_unit = "FOV"; cd.angle = fov if W >= H else fov; cd.clip_start = .01
S.render.resolution_x, S.render.resolution_y = W, H; S.cycles.samples = int(opt.get("spp", 48)); S.cycles.use_denoising = True; S.cycles.max_bounces = 6; S.view_settings.view_transform = "AgX"; S.view_settings.look = "AgX - Medium High Contrast"; S.view_settings.exposure = float(opt.get("ev", 0)); S.render.threads_mode = "FIXED"; S.render.threads = 3
S.render.filepath = str(Path(pos[0]).resolve()); S.render.image_settings.file_format = "PNG"; bpy.ops.render.render(write_still=True)
