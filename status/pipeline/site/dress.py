"""Everything that stands around the building as instances: trees, street furniture, parked cars, traffic, ground cover.  One command, always the same result:
    python3 status/pipeline/site/dress.py            all lists
    python3 status/pipeline/site/dress.py trees …    only these (trees street traffic parked scrub)
Reads the survey (data/site/objects.json, ground.json, levels.json), the assets that exist at the moment (assets/plants, street, vehicles) and data/street_items.json; writes data/instances/site_{trees,street,parked,scrub}.json and
data/site/traffic.json.  Run it again whenever one of them changes: missing models are replaced by the nearest relative or keep their agreed id.  Prints what it placed, moved and left out."""
import importlib, json, sys, time

ALL = ["trees", "street", "traffic", "parked", "scrub", "check"]; want = [a for a in sys.argv[1:] if a in ALL] or ALL
if "street" in want and "traffic" not in want: print("note: traffic.json holds the places of all signal lenses; run `traffic` too when a signal has moved")
for n in want:
    try: m = importlib.import_module("dress_" + n)
    except ModuleNotFoundError as e:
        if e.name != "dress_" + n: raise
        continue
    t = time.time(); rep = m.build()[1]; print(f"-- {n} {time.time() - t:.1f} s"); print("\n".join(f"   {k}: {json.dumps(v, ensure_ascii=False) if not isinstance(v, list) else str(len(v)) + ' ' + json.dumps(v[:14], ensure_ascii=False)}" for k, v in rep.items()))
