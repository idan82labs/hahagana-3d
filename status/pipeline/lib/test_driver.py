#!/usr/bin/env python3
"""Tests of the driver (showcase.py, lib/steps.py, lib/root.py, bake/light.py, tools/library.json, requirements.txt): python3 status/pipeline/lib/test_driver.py, some seconds."""
import ast, json, os, re, subprocess, sys, tempfile, time, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent; PIPE = HERE.parent; HOME = PIPE.parent; TMP = Path(tempfile.mkdtemp(prefix="driver-")); ROOT = TMP / "house"; (ROOT / "data").mkdir(parents=True)
os.environ.update(SHOWCASE_ROOT=str(ROOT), HEAVY_HELD="1"); os.environ.pop("SHOWCASE_WORK", None); sys.path[:0] = [str(HERE), str(PIPE / "bake"), str(PIPE)]
LEVELS = {"slab": .35, "ceiling": 2.8, "storey": 3.6, "levels": [{"id": "L00", "ffl": 0, "h": 4.8, "role": "ground", "plan": "L00", "facade": "ground"}, {"id": "L01", "ffl": 4.8, "h": 3.6, "role": "office", "plan": "L01", "facade": "typ"},
                                                                 {"id": "L02", "ffl": 8.4, "h": 3.6, "role": "office", "plan": "L01", "facade": "typ"}, {"id": "L03", "ffl": 12, "h": 3, "role": "roof", "plan": "L03", "facade": "roof"}]}
(ROOT / "data/levels.json").write_text(json.dumps(LEVELS)); (ROOT / "building.json").write_text('{"id": "house", "place": {"lat": 32.8, "lon": 35, "tz": "Asia/Jerusalem", "date": "04-21", "bearing": 104}}')
import light, root, showcase, steps as S  # noqa: E402

shell = lambda t: ["bash", "-c", t.replace("ROOT", str(ROOT))]


class Steps(unittest.TestCase):
    def setUp(s): s.M = S.Machine(4, 8); s.f = ROOT / "in.txt"; s.f.write_text("a"); (ROOT / "out.txt").unlink(missing_ok=True); S.BOOK.unlink(missing_ok=True)
    def step(s, t="cat ROOT/in.txt > ROOT/out.txt", **k): return S.Step(k.pop("name", "x"), shell(t), inputs=["in.txt"], out=["out.txt"], lane="none", **k)

    def test_only_what_changed(s):
        s.assertTrue(S.do(s.step(), s.M)); s.assertFalse(S.do(s.step(), s.M)); s.f.write_text("bb"); s.assertIn("in.txt has changed", S.stale(s.step())); s.assertTrue(S.do(s.step(), s.M)); s.assertEqual((ROOT / "out.txt").read_text(), "bb")
        s.assertTrue(S.do(s.step(options={"q": 2}), s.M)); s.assertFalse(S.do(s.step(options={"q": 2}), s.M)); (ROOT / "out.txt").unlink(); s.assertIn("missing", S.stale(s.step(options={"q": 2})))

    def test_two_that_write_into_the_same_file(s):
        first, second = s.step("cat ROOT/in.txt > ROOT/out.txt", name="first"), s.step("grep -q more ROOT/out.txt || echo more >> ROOT/out.txt", name="second", since=["first"]); [S.do(x, s.M) for x in (first, second)]; s.assertIsNone(S.stale(first)); s.assertIsNone(S.stale(second))
        s.f.write_text("other"); time.sleep(1.1); S.do(first, s.M); s.assertIn("first", S.stale(S.Step("second", second.run, since=["first"], out=["out.txt"], lane="none")) or ""); S.do(second, s.M); s.assertIn("more", (ROOT / "out.txt").read_text())

    def test_what_a_later_stage_adds(s):
        f = ROOT / "data/offices.json"; f.write_text('[{"id": "a", "area": 5}]'); x = S.Step("x", shell("true"), inputs=["data/offices.json:-views"], lane="none"); S.do(x, s.M); f.write_text('[{"id": "a", "area": 5, "views": ["S"]}]'); s.assertIsNone(S.stale(x)); f.write_text('[{"id": "a", "area": 6}]'); s.assertIn("offices", S.stale(x))

    def test_failure_says_what_to_do(s):
        with s.assertRaises(S.Stop) as e: S.do(s.step("echo \"No module named 'shapely'\"; exit 1"), s.M)
        s.assertIn("doctor", e.exception.todo); s.assertIn("shapely", str(e.exception)); s.assertFalse(e.exception.ask); s.assertIn("did not finish", S.stale(s.step()))
        with s.assertRaises(S.Stop) as e: S.do(s.step("echo which floor is this?; exit 3"), s.M)
        s.assertTrue(e.exception.ask)
        with s.assertRaises(S.Stop) as e: S.do(s.step("echo \"left out: No module named 'pythoncdt'\"; exit 0"), s.M)
        s.assertIn("not complete", str(e.exception)); s.assertIn("pythoncdt", e.exception.todo)
        with s.assertRaises(S.Stop) as e: S.do(S.Step("y", shell("true"), needs=[("data/plan/*.json", "plan")]), s.M)
        s.assertIn("--from plan", e.exception.todo)

    def test_killed_for_memory_is_started_again(s):
        real, S.time.sleep = time.sleep, lambda t: None
        try: s.assertTrue(S.do(s.step("[ -e ROOT/once ] || { touch ROOT/once; kill -9 $$; }; cp ROOT/in.txt ROOT/out.txt"), s.M))
        finally: S.time.sleep = real

    def test_order_and_failure_of_one(s):
        L = [s.step("echo c >> ROOT/order", name="c", after=["b"]), s.step("sleep .2; echo a >> ROOT/order", name="a"), s.step("echo b >> ROOT/order", name="b", after=["a"]), s.step("exit 1", name="bad"), s.step(name="late", after=["bad"]), s.step("true", name="free")]
        r = S.graph(L, s.M); s.assertEqual((ROOT / "order").read_text().split(), ["a", "b", "c"]); s.assertIsInstance(r["bad"], S.Stop); s.assertIn("not started", str(r["late"])); s.assertTrue(r["free"])

    def test_what_the_showcase_can_do_without(s):
        L = [s.step("exit 1", name="extra", spare="a picture"), s.step("echo late > ROOT/late", name="late", after=["extra"])]; r = S.graph(L, s.M); s.assertIs(r["extra"], False); s.assertTrue(r["late"]); s.assertIn("did not finish", S.stale(L[0]))

    def test_computing_time(s): S.do(s.step("python3 -c 'sum(range(30000000))'; echo x > ROOT/out.txt"), s.M); s.assertGreater(S.book()["x"]["cpu"], .1)

    def test_machine_shares_memory(s):
        most, now, M = [0], [0], S.Machine(8, 4)
        def run(log): now[0] += 1; most[0] = max(most[0], now[0]); time.sleep(.05); now[0] -= 1
        S.graph([S.Step(f"m{i}", run, gb=2) for i in range(6)], M); s.assertEqual(most[0], 2)

    def test_work_elsewhere(s): (S.WORK / "draw").mkdir(parents=True, exist_ok=True); (S.WORK / "draw/a.json").write_text("{}"); s.assertEqual(S.found(["work/draw/*.json"], ROOT), [S.WORK / "draw/a.json"])


class Building(unittest.TestCase):
    def test_levels(s):
        s.assertEqual(root.plans("office"), ["L01"]); s.assertEqual(root.plans(), ["L00", "L01", "L03"])
        out = subprocess.check_output([sys.executable, "-c", "from root import levels; print([(l['id'], l['role'], l['plan'], l['facade']) for l in levels()])"], cwd=HERE, env={k: v for k, v in os.environ.items() if k != "SHOWCASE_ROOT"}, text=True); L = ast.literal_eval(out)
        s.assertEqual((L[0][1], L[-1][1], L[1][3], L[5][3]), ("ground", "roof", "L01", "typ"))       # STATUS, whose file may still be without roles

    def test_first_file(s):
        a = showcase.argparse.Namespace(name="X", name_he=None, address=None, address_he=None, website=None, color=None, tz=None, lat=None, lon=35.0, bearing=None, ground_h=None, office_h=None, storeys=None, facade=None); b = showcase.first(a, ROOT); s.assertIn("place.lat", b["assumed"]); s.assertNotIn("place.lon", b["assumed"]); s.assertNotIn("name.en", b["assumed"]); s.assertIn("name.he", b["assumed"])
        t = showcase.lines(b); s.assertEqual(json.loads(t), b); s.assertLess(max(map(len, t.splitlines())), 180); s.assertLess(len(t.splitlines()), 50)

    def test_library(s):
        code, files = showcase.library(); s.assertGreater(len(files), 800)
        for f in ("data/levels.json", "data/shots.json", "data/offices.json", "assets/geo/bld_L01.glb", "assets/ui/logo.svg", "assets/bake/manifest.json", "data/building.json"): s.assertNotIn(f, files)
        js = f"process.chdir({json.dumps(str(HOME))}); const {{inLibrary}} = await import('./tools/root.mjs'); console.log(JSON.stringify({json.dumps(files[::25] + ['data/levels.json', 'assets/street/sign_street_name.glb'])}.map(inLibrary)))"
        r = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", js], cwd=HOME)); s.assertTrue(all(r[:-2]) and not any(r[-2:]))       # Python and Node read the list alike

    def test_links(s):
        showcase.link(ROOT, True); f = ROOT / "assets/furniture/chair_task.glb"; s.assertTrue(f.is_symlink() and f.exists()); s.assertEqual(showcase.link(ROOT, True), 0); s.assertTrue((ROOT / "assets/ui/logo-mark.svg").read_text().startswith("<svg"))
        own = ROOT / "data/materials.json"; own.unlink(); own.write_text("{}"); showcase.link(ROOT, True); s.assertEqual(own.read_text(), "{}"); own.unlink()      # a building's own file wins


    def test_clean(s):
        import contextlib, io
        L = showcase.library()[1]; lib = next(f for f in L if f.startswith("assets/furniture/") and f.endswith(".glb")); showcase.link(ROOT, True); mine = ROOT / "assets/furniture/own_desk.glb"; mine.write_bytes(b"packed"); W = S.WORK
        for f, b in ((lib, b"library"), ("assets/furniture/own_desk.glb", b"raw"), ("assets/geo/bld_L01.glb", b"raw")): p = W / "raw" / f; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b)
        (ROOT / "assets/geo").mkdir(parents=True, exist_ok=True); (ROOT / "assets/geo/bld_L01.glb").write_bytes(b"packed"); (W / "light").mkdir(exist_ok=True); (W / "light/L01A.cache").write_bytes(b"x" * 99); a = showcase.argparse.Namespace(id=str(ROOT), all=False)
        with contextlib.redirect_stdout(io.StringIO()): showcase.clean(a)
        s.assertEqual(sorted(p.name for p in (W / "raw").rglob("*.glb")), ["bld_L01.glb", "own_desk.glb"]); s.assertFalse((W / "light/L01A.cache").exists()); s.assertTrue((ROOT / lib).exists()); mine.unlink(); (ROOT / "assets/geo/bld_L01.glb").unlink()

    def test_questions_of_all_stages(s):
        import contextlib, io
        f = ROOT / "report/questions.json"; f.parent.mkdir(exist_ok=True); f.write_text('[{"id": "door-1", "level": "L01", "what": "no way in", "assumed": "none", "sure": 0.3, "answer": "a line"}]'); a = S.WORK / "site/ask.json"; a.parent.mkdir(parents=True, exist_ok=True)
        for text in ("which corner?", "which side?"):                                           # the second run replaces what the first has added
            a.write_text(json.dumps([{"id": "site-corner", "level": None, "what": text, "assumed": None}])); t = io.StringIO()
            with contextlib.redirect_stdout(t): showcase.questions(ROOT, S)
            s.assertEqual([q["what"] for q in json.loads(f.read_text())], ["no way in", text]); s.assertIn(f"- {text}\n", t.getvalue()); s.assertIn('L01 no way in: taken "none" (sure: 0.3)', t.getvalue())


class Light(unittest.TestCase):
    def test_other_coordinates_other_date(s):
        """new light map coordinates in a model of the same size: whoever goes by size and date (tools/pack.mjs, steps.sha) must see them"""
        prog = """
import sys, json, struct, numpy as np; sys.path.insert(0, %r)
from pathlib import Path; import unwrap as U
D = Path(%r); raw, lit = D / "raw", D / "lit"; f = raw / "assets/geo/bld_L01.glb"; f.parent.mkdir(parents=True); B = np.zeros((3, 3), "<f4").tobytes()
t = json.dumps(dict(asset=dict(version="2.0"), buffers=[dict(byteLength=36)], bufferViews=[dict(buffer=0, byteOffset=0, byteLength=36)], accessors=[dict(bufferView=0, componentType=5126, count=3, type="VEC3")], meshes=[dict(name="L01/walls", primitives=[dict(attributes=dict(POSITION=0))])])).encode(); t += b" " * (-len(t) %% 4)
f.write_bytes(struct.pack("<IIIII", 0x46546C67, 2, 28 + len(t) + 36, len(t), 0x4E4F534A) + t + struct.pack("<II", 36, 0x004E4942) + B); base = U.Glb(f).base; T = lit / "assets/geo/bld_L01.glb"; seen = []; pic = np.zeros((4, 4), np.uint8)
for k in (0, 1, 1):
    r = dict(level="L01", J=dict(files=[dict(glb="assets/geo/bld_L01.glb", id=f"{k:08x}", base=base)], charts=[], faces=[], seams=[], joints=[]), UV={("bld_L01", 0, 0): np.full((3, 2), k / 4, "f4")}, F=pic, C=pic); assert U.install(r, {"bld_L01": f}, lit, D / "atlas") is None; q = T.stat(); seen.append([q.st_size, q.st_mtime_ns, U.Glb(T).ids["L01"]])
print(json.dumps([f.stat().st_mtime_ns, seen]))
""" % (str(PIPE / "bake"), str(TMP / "coordinates")); (TMP / "try_unwrap.py").write_text(prog); r = subprocess.run([sys.executable, str(TMP / "try_unwrap.py")], capture_output=True, text=True, cwd=HOME); s.assertEqual(r.returncode, 0, r.stderr[-600:]); raw, (a, b, c) = json.loads(r.stdout.splitlines()[-1])
        s.assertEqual(a[0], b[0]); s.assertNotEqual(a[2], b[2]); s.assertGreater(a[1], raw); s.assertGreaterEqual(b[1] - a[1], 10**6, "the date tells that the coordinates are others"); s.assertEqual(b, c)

    def test_sun_keys(s):
        near = dict(lat=32.8, lon=35.0, tz=3.0, date=[2026, 4, 21]); s.assertIsNone(light.sun_keys(near))
        far = light.sun_keys(dict(lat=52.5, lon=13.4, tz=2.0, date=[2026, 6, 21])); a, b = light.daylight(dict(lat=52.5, lon=13.4, tz=2.0, date=[2026, 6, 21])); s.assertAlmostEqual(a, 4.72, 1); s.assertAlmostEqual(b, 21.55, 1); s.assertTrue(a < far[0] < far[-1] < b); s.assertEqual(far, sorted(far))

    def test_volume(s):
        g = light.grid({"L01": {"outline": [[0, 0], [44.6, 0], [44.6, 24.3], [0, 24.3]]}}); s.assertEqual((g["origin"], g["step"], g["size"]), ([-.5, -.5], 1.0, [47, 26])); s.assertGreater(light.grid({"a": {"outline": [[0, 0], [150, 90]]}})["step"], 1)
        h = light.heights(); s.assertEqual(h["*"], [.4, 1.5, 2.6]); s.assertGreater(h["L00"][2], 3); s.assertEqual(light.place()["tz"], 3.0)


class Requirements(unittest.TestCase):
    """every package that a stage imports stands in requirements.txt, and nothing else"""
    NAMES = {"cv2": "opencv-python-headless", "PIL": "pillow", "skimage": "scikit-image", "fontTools": "fonttools"}; ENTRY = ["showcase.py", "read/cli.py", "recognise/run.py", "shell/run.py", "building/interior.py", "fitout/run.py", "plot/run.py", "views/run.py", "bake/light.py", "bake/unwrap.py", "rooms/rooms.py"]

    def test_complete(s):
        have = set(re.findall(r"^([\w.\-]+)==", (PIPE / "requirements.txt").read_text(), re.M)); files, need = S.reach(*(f"pipeline/{e}" for e in s.ENTRY)); need = {s.NAMES.get(m, m): sorted(f)[:3] for m, f in need.items()}
        s.assertGreater(len(files), 90); s.assertEqual({k: v for k, v in need.items() if k not in have}, {}); s.assertEqual(have - set(need), set())


if __name__ == "__main__":
    try: unittest.main(verbosity=1)
    finally: import shutil; shutil.rmtree(TMP, ignore_errors=True)
