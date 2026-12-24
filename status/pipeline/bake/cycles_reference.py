"""Reference for engine/crates/rt-core/tests/cycles.rs: renders two small scenes with Blender Cycles and stores the mean radiance of image regions.
usage: status/tools/heavy python3 status/pipeline/bake/cycles_reference.py [samples]      (needs bpy; ~20 s)
Every scene is rendered with 8 seeds, so that the file also knows its own noise (standard error of each region's mean).
The JSON holds the scenes as well (z up, metres, linear colours), so both renderers read the same numbers."""
import json, math, os, sys, tempfile
import bpy, numpy as np
from mathutils import Vector
OUT = os.path.join(os.path.dirname(__file__), '../../engine/crates/rt-core/tests/data/cycles_reference.json')
SPP = int(sys.argv[1]) if len(sys.argv) > 1 else 512
SEEDS = 8
W, H, GRID = 96, 72, 12  # region = GRID x GRID pixels


def quad(m, *p): return {"mat": m, "quad": p}
def box(m, c, s, rot=0): return {"mat": m, "box": [c, s, rot]}
def ball(m, c, r): return {"mat": m, "sphere": [c, r]}


MATS = {"white": dict(color=[.73, .73, .73]), "red": dict(color=[.63, .065, .05]), "green": dict(color=[.14, .45, .091]), "lamp": dict(emit=[17, 12, 6]),
        "copper": dict(color=[.95, .64, .54], metal=1, rough=.35), "steel": dict(color=[.8, .8, .82], metal=1, rough=.6), "lacquer": dict(color=[.05, .16, .5], spec=.5, rough=.3), "stone": dict(color=[.5, .45, .38])}
CORNELL = {"cam": [[2.78, -8.0, 2.73], [2.78, 0, 2.73], 38.0], "env": [0, 0, 0], "geo": [
    quad("white", [0, 0, 0], [5.56, 0, 0], [5.56, 5.59, 0], [0, 5.59, 0]), quad("white", [0, 0, 5.49], [0, 5.59, 5.49], [5.56, 5.59, 5.49], [5.56, 0, 5.49]),
    quad("white", [0, 5.59, 0], [5.56, 5.59, 0], [5.56, 5.59, 5.49], [0, 5.59, 5.49]), quad("red", [0, 0, 0], [0, 5.59, 0], [0, 5.59, 5.49], [0, 0, 5.49]),
    quad("green", [5.56, 0, 0], [5.56, 0, 5.49], [5.56, 5.59, 5.49], [5.56, 5.59, 0]), quad("lamp", [2.13, 2.27, 5.48], [2.13, 3.32, 5.48], [3.43, 3.32, 5.48], [3.43, 2.27, 5.48]),
    box("white", [1.86, 3.51, 0], [1.6, 1.6, 3.3], 17), box("copper", [3.7, 1.69, 0], [1.6, 1.6, 1.65], -18), ball("steel", [1.3, 1.2, .8], .8)]}
OUTSIDE = {"cam": [[6, -9, 3.2], [0, 0, 1.0], 36.0], "env": [.9, 1.3, 2.0], "sun": dict(dir=[-.5, -.55, .67], e=[60, 54, 42], angle=.0093 * 4), "geo": [
    quad("stone", [-60, -60, 0], [60, -60, 0], [60, 60, 0], [-60, 60, 0]), box("white", [-1.6, 1.5, 0], [2.6, 2.0, 2.8], 20), box("lacquer", [1.3, .4, 0], [1.4, 1.4, 1.4], -30),
    ball("copper", [-.6, -1.6, .7], .7), ball("lacquer", [1.9, -1.9, .5], .5), ball("steel", [3.2, 1.6, .9], .9)]}


def build(sc):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = bpy.context.scene
    mats = {}
    for k, d in MATS.items():
        m = bpy.data.materials.new(k); m.use_nodes = True; n = m.node_tree; n.nodes.clear(); out = n.nodes.new('ShaderNodeOutputMaterial')
        if 'emit' in d:
            e = n.nodes.new('ShaderNodeEmission'); s = max(d['emit']); e.inputs['Color'].default_value = (*[v / s for v in d['emit']], 1); e.inputs['Strength'].default_value = s
            # one-sided: the back is black
            g = n.nodes.new('ShaderNodeNewGeometry'); mix = n.nodes.new('ShaderNodeMixShader'); b = n.nodes.new('ShaderNodeBsdfDiffuse'); b.inputs['Color'].default_value = (0, 0, 0, 1)
            n.links.new(g.outputs['Backfacing'], mix.inputs[0]); n.links.new(e.outputs[0], mix.inputs[1]); n.links.new(b.outputs[0], mix.inputs[2]); n.links.new(mix.outputs[0], out.inputs[0])
        elif 'rough' in d:
            p = n.nodes.new('ShaderNodeBsdfPrincipled'); p.inputs['Base Color'].default_value = (*d['color'], 1); p.inputs['Metallic'].default_value = d.get('metal', 0); p.inputs['Roughness'].default_value = d['rough']
            p.distribution = 'MULTI_GGX'; p.inputs['IOR'].default_value = 1.5; n.links.new(p.outputs[0], out.inputs[0])
        else:
            p = n.nodes.new('ShaderNodeBsdfDiffuse'); p.inputs['Color'].default_value = (*d['color'], 1); p.inputs['Roughness'].default_value = 0; n.links.new(p.outputs[0], out.inputs[0])
        mats[k] = m
    for g in sc["geo"]:
        if "quad" in g: v = [Vector(p) for p in g["quad"]]; f = [(0, 1, 2, 3)]
        elif "box" in g:
            (cx, cy, cz), (sx, sy, sz), r = g["box"]; c, s = math.cos(math.radians(r)), math.sin(math.radians(r))
            v = [Vector((cx + x * sx / 2 * c - y * sy / 2 * s, cy + x * sx / 2 * s + y * sy / 2 * c, cz + z * sz)) for z in (0, 1) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            f = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        else:
            c, r = g["sphere"]; bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64, radius=r, location=c); o = bpy.context.object; o.data.materials.append(mats[g["mat"]]); o.data.shade_smooth(); continue
        me = bpy.data.meshes.new('m'); me.from_pydata(v, [], f); me.materials.append(mats[g["mat"]]); S.collection.objects.link(bpy.data.objects.new('o', me))
    w = bpy.data.worlds.new('w'); S.world = w; w.use_nodes = True; b = w.node_tree.nodes['Background']; e = max(max(sc["env"]), 1e-9); b.inputs[0].default_value = (*[v / e for v in sc["env"]], 1); b.inputs[1].default_value = e
    if "sun" in sc:
        l = bpy.data.lights.new('sun', 'SUN'); s = max(sc["sun"]["e"]); l.energy = s; l.color = [v / s for v in sc["sun"]["e"]]; l.angle = sc["sun"]["angle"]
        o = bpy.data.objects.new('sun', l); o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = Vector(sc["sun"]["dir"]).to_track_quat('Z', 'Y'); S.collection.objects.link(o)
    eye, look, fov = sc["cam"]; c = bpy.data.cameras.new('c'); c.sensor_fit = 'VERTICAL'; c.angle = math.radians(fov); o = bpy.data.objects.new('c', c); o.location = eye; o.rotation_mode = 'QUATERNION'
    o.rotation_quaternion = (Vector(look) - Vector(eye)).to_track_quat('-Z', 'Y'); S.collection.objects.link(o); S.camera = o
    R = S.render; R.engine = 'CYCLES'; R.resolution_x, R.resolution_y, R.resolution_percentage = W, H, 100
    C = S.cycles; C.device = 'CPU'; C.samples = SPP // SEEDS; C.use_adaptive_sampling = False; C.use_denoising = False; C.pixel_filter_type = 'BOX'; C.filter_width = 1; C.sample_clamp_direct = C.sample_clamp_indirect = 0; C.blur_glossy = 0
    C.max_bounces = C.diffuse_bounces = C.glossy_bounces = 64; C.min_light_bounces = 8; C.caustics_reflective = True
    f = os.path.join(tempfile.mkdtemp(), 'r.exr'); R.filepath = f; R.image_settings.file_format = 'OPEN_EXR'; R.image_settings.color_depth = '32'; runs = []
    for seed in range(SEEDS):
        C.seed = seed; bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(f); im.colorspace_settings.name = 'Non-Color'; a = np.empty(W * H * 4, np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im)
        runs.append(a.reshape(H, W, 4)[::-1, :, :3].reshape(H // GRID, GRID, W // GRID, GRID, 3).mean((1, 3)).reshape(-1, 3))
    return np.mean(runs, 0), np.std(runs, 0, ddof=1) / SEEDS ** .5


res = {"_doc": "written by status/pipeline/bake/cycles_reference.py; regions = mean linear radiance of 12 x 12 pixel blocks, row by row from the top left; error = standard error of these means", "blender": bpy.app.version_string, "samples": SPP, "size": [W, H, GRID], "materials": MATS, "scenes": {}}
for k, s in (("cornell", CORNELL), ("outside", OUTSIDE)):
    mean, error = build(s); res["scenes"][k] = {**s, "regions": np.round(mean, 5).tolist(), "error": np.round(error, 6).tolist()}
os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump(res, open(OUT, 'w'), separators=(',', ':')); print('written', os.path.normpath(OUT))
