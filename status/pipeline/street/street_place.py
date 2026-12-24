"""Turns the surveyed street objects (data/site/objects.json -> street) into a ready list of instances: data/street_items.json (schema of data/instances/*.json:
id = path of the GLB, p, z, rot, s, v; src = index of the object in objects.json -> street, part = pole | arm | head | head_arm | ped | disc | top | null, sym = arrow
of a signal head). Picks the variant that fits height, size and note, splits a traffic signal into pole, arm, heads and plates, puts boards and discs on the axis of
the lamp pole that carries them. Objects without a model yet are listed under "missing".  Run: python3 street_place.py"""
import json, math
from collections import Counter
from pathlib import Path
from street_signals import POLES, ARMS, CROOKS, SLOPE

ROOT = Path(__file__).resolve().parents[2]
S = json.loads((ROOT / "data/site/objects.json").read_text()); ST = S["street"]; REC = json.loads((ROOT / "data/street.json").read_text()); out, missing, SRC = [], Counter(), [0]
near = lambda v, L: min(L, key=lambda q: abs(math.log(v / q))); wrap = lambda d: (d + 180) % 360 - 180; PART = dict(crook="arm")


def put(o, name, dx=0.0, dy=0.0, dz=0.0, rot=None, s=1.0, p=None):
    """dx, dy, dz in the frame of the object (y = its front, x = 90 degrees clockwise from it)"""
    r = math.radians(o["rot"]); x, y = p or o["p"]
    if not (ROOT / f"assets/street/{name}.glb").exists(): missing[name] += 1; return
    m = REC.get(name, {}); part = m.get("part"); out.append(dict(id=f"assets/street/{name}.glb", p=[round(x + dx * math.cos(r) - dy * math.sin(r), 3), round(y + dx * math.sin(r) + dy * math.cos(r), 3)], z=round(o["z"] + dz, 3), rot=round((o["rot"] if rot is None else rot) % 360, 1), s=round(s, 3), v=0, src=SRC[0], part=PART.get(part, part), sym=m.get("sym")))


def by_height(o, models, **k): m = min(models, key=lambda q: abs(math.log(o["h"] / models[q]))); put(o, m, s=o["h"] / models[m], **k)


def carrier(o, kinds=("lamp_", "traffic_light"), r=.35):
    """position of the pole a board is fixed to"""
    q = min((x for x in ST if x["asset"].startswith(kinds)), key=lambda x: math.dist(x["p"], o["p"])); return q["p"] if math.dist(q["p"], o["p"]) < r else None


# ---- which lens burns: one moment of the signal plan, Bar-Yehuda has green
def group(o):
    x, y = o["p"]; r = wrap(o["rot"]); note = o.get("note") or ""; along = 45 < abs(r) < 135
    if "left turn" in note and "faces" not in note: return "red"
    if x > 200 and y > 50: return "red"
    if y < -100 and x < 60: return "red" if along else "green"               # second junction and the one further up the hill: HaShalom has green
    return "green" if along else "red"


def signal(o):
    h, st, note, arm = o["h"], group(o), o.get("note") or "", o.get("arm"); sym = "" if "faces" in note else "_left" if "left turn" in note else "_right" if note.startswith("right turn") else ""; crook = "curved top" in note or "diamond" in note
    R = math.radians; d = wrap(arm["rot"] - o["rot"]) if arm else 0; at = lambda l: (-l * math.sin(R(d)), l * math.cos(R(d)))
    if arm and crook:
        L = near(arm["len"], CROOKS); k = arm["len"] / L; hp = h - .41 * arm["len"]; m = near(hp, POLES); put(o, f"signal_pole_{round(m * 100)}", s=hp / m); put(o, f"signal_crook_{round(L * 100)}", dz=hp, rot=arm["rot"], s=k); x, y = at(arm["len"]); ze = hp + .05; put(o, f"signal_head_arm{sym}_{st}", x, y, ze)
        if "diamond" in note: x, y = at(arm["len"] * .5); put(o, "sign_diamond_blue", x, y + .02, hp + .41 * arm["len"] - .42)
    else:
        m = near(h, POLES); put(o, f"signal_pole_{round(m * 100)}", s=h / m)
        if arm: L = near(arm["len"], ARMS); put(o, f"signal_arm_{round(L * 100)}", dz=h - .12, rot=arm["rot"], s=arm["len"] / L); x, y = at(arm["len"]); ze = h - .12 + arm["len"] * math.tan(R(SLOPE)); put(o, f"signal_head_arm{sym}_{st}", x, y, ze)
        if "no-left-turn" in note: put(o, "sign_no_left", x, y, ze + .72)
    if not arm: put(o, f"signal_head{sym}_{st}", dz=h - .56)
    elif "two heads" in note: [put(o, f"signal_head_{st}", dz=3.0, dx=q * .21) for q in (-1, 1)]
    elif "faces north-east" in note: put(o, "signal_head_left_red", dz=3.0, rot=7.3)
    elif "faces south-west" in note: put(o, f"signal_head_{st}", dz=2.7, rot=-172.7)
    else: put(o, f"signal_head{sym}_{st}", dz=2.95)
    if "camera" in note: put(o, "signal_camera", dz=h)


def ped(o):
    g = "_green" if (45 < abs(wrap(o["rot"])) < 135) != (o["p"][1] < -100) else ""; g = "" if abs(wrap(o["rot"]) + 22.7) < 1 else g
    if "disc" in (o.get("note") or ""): put(o, "ped_signal_disc" + g, s=o["h"] / 3.5)
    else: by_height(o, {f"ped_signal_270{g}": 2.7, f"ped_signal{g}": 3.2, f"ped_signal_360{g}": 3.6})


def size(o, models, **k):
    """nearest model by the first two sizes, scaled to the mean of width and depth"""
    q = o["size"]; f = lambda m: abs(math.log(q[0] / m[0])) + abs(math.log(q[1] / m[1])); n = min(models, key=lambda i: f(models[i])); m = models[n]; put(o, n, s=math.sqrt(q[0] * q[1] / (m[0] * m[1])), **k)


def one(o):
    a, note = o["asset"], o.get("note") or ""; h = o.get("h"); v = o.get("variant"); q = o.get("size"); pick = lambda n: int(abs(o["p"][0] * 7 + o["p"][1] * 13)) % n
    if a == "lamp_double": by_height(o, dict(lamp_double=10.5, lamp_double_8=8.4))
    elif a == "lamp_single": by_height(o, dict(lamp_single=10.5, lamp_single_8=8.0))
    elif a == "lamp_post": by_height(o, dict(lamp_post_tall=11.0) if h > 7 else dict(lamp_post=4.5))
    elif a == "lamp_disc": by_height(o, dict(lamp_disc=8.7))
    elif a == "traffic_light": signal(o)
    elif a == "ped_signal": ped(o)
    elif a == "ped_button": by_height(o, dict(ped_button=1.2, ped_button_180=1.8))
    elif a == "sign_keep_right": put(o, "sign_keep_right_pole", p=carrier(o)) if carrier(o) else put(o, a, s=h / 1.2)
    elif a == "sign_street_name": put(o, a if "משה" in (o.get("text") or "") else a + "_hashalom", s=h / 2.5)
    elif a == "sign_plate": put(o, "sign_no_stopping" if "stopping" in note else "sign_parking" if "parking" in note else a)
    elif a == "sign_board_red": put(o, "sign_board_red_rail") if h < 1.5 else put(o, "sign_board_red_large" if "1.2 x 1.5" in note else a, p=carrier(o))
    elif a in ("sign_board_yellow", "sign_board_dark"): put(o, a, p=carrier(o))
    elif a == "bus_shelter": ad = "advertising" in note; put(o, "bus_shelter_ad" if ad else a, s=q[0] / (4.3 if ad else 4.45))
    elif a == "metronit_station": size(o, dict(metronit_station=(9.3, 1.9), metronit_station_480=(4.8, 1.9)))
    elif a == "utility_cabinet": n, z = {.9: ("utility_cabinet", 1.8) if q[2] < 2 else ("utility_cabinet_grey", 2.2), .7: ("utility_cabinet_70", 2.1), 1.1: ("utility_cabinet_110", 2.2)}[q[0]]; put(o, n, s=q[2] / z)
    elif a == "hydrant": n, z = ("hydrant_green", 1.8) if "thick green" in note else ("hydrant_low", 1.2) if "green column" in note or h < 1.4 else (a, 1.8); put(o, n, s=h / z)
    elif a == "water_valves": put(o, {4.0: a, 2.2: "water_valves_blue", 1.4: "water_valves_red"}[q[0]])
    elif a == "pole_wood": n, z = ("pole_concrete", 6.4) if "concrete" in note else ("pole_wood_cross", 10.1) if "cross arm" in note else ("pole_wood_lamp", 10.7) if "street lamp" in note else (a, 10.0); put(o, n, s=h / z, rot=66 if "cross arm" in note else None)
    elif a == "power_mast_transformer": put(o, a, s=h / 15.7)
    elif a == "stadium_mast": put(o, a if h > 35 else "stadium_mast_26", s=h / (43.5 if h > 35 else 26.4))
    elif a == "shade_sail": put(o, {"green": "shade_sail_green", "blue": a, "green_purple_grey": "shade_sail_four", "green_purple": "shade_sail_two"}[v])
    elif a == "pergola_fan": put(o, a, s=q[0] / 4.3)
    elif a == "pavilion_round": put(o, a, s=q[0] / 6.3)
    elif a == "rock_pile_white": size(o, dict(rock_pile_white=(6.0, 4.0), rock_pile_white_small=(4.0, 3.0)))
    elif a == "concrete_slab": put(o, {4.6: a, 3.6: "concrete_slab_long", 3.3: "concrete_slab_mid"}[q[0]])
    elif a == "grave_plot": size(o, dict(grave_plot=(2.5, 3.3), grave_plot_large=(3.6, 4.1)))
    elif a == "grave_white": put(o, ("grave_white", "grave_white_b", "grave_white_c")[pick(3)], s=q[1] / 2.1)
    elif a == "grave_ring": put(o, ("grave_ring", "grave_ring_b")[pick(2)], s=q[1] / 1.9)
    elif a == "manhole_shaft": put(o, a if q[2] > 1.5 else "manhole_shaft_low", s=q[0] / (1.6 if q[2] > 1.5 else 1.3))
    elif a == "sheets_fallen": size(o, dict(sheets_fallen=(1.0, 7.3), sheets_fallen_short=(1.0, 4.1), sheets_fallen_crumpled=(1.2, 2.6)))
    elif a == "goods_stack": return                       # data/instances/site_yard.json
    else: put(o, a)


for i, o in enumerate(ST): SRC[0] = i; one(o)
f = ROOT / "data/street_items.json"; f.write_text(json.dumps(dict(schema="status-instances/1", frame="B, z absolute", _doc="Ready instances of every street object of data/site/objects.json (pipeline/street/street_place.py; run it again when the survey changes). goods_stack is in data/instances/site_yard.json.", missing=dict(missing), items=out), ensure_ascii=False, separators=(",", ":")).replace('{"id"', '\n{"id"') + "\n")
print(f, len(out), "items from", len(ST), "objects;", "missing models:", dict(missing))
