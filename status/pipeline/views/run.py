#!/usr/bin/env python3
"""Stage `views`: opening view, named views, tours, texts for the viewer (status/PIPELINE.md, sections 3.6 and 3.9; README.md beside this file).

    SHOWCASE_ROOT=buildings/ID python3 status/pipeline/views/run.py [--only shots|tours|facts] [--list]
"""
import argparse, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sight import House, other                                                                                      # noqa: E402

STEPS = ("shots", "tours", "facts")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("--only", choices=STEPS); p.add_argument("--list", action="store_true"); a = p.parse_args()
    if a.list: print("\n".join(STEPS)); return
    other(); t0 = time.time(); say = lambda *q: print(f"[{time.time() - t0:5.1f} s]", *q, flush=True); H = House(); on = lambda k: a.only in (None, k)          # every step builds on the ones before it; --only writes just its own file
    import shots
    S = shots.Shots(H)
    if on("shots"): say("shots:", ", ".join(shots.write(S)))
    if a.only == "shots": return
    import tours
    T = tours.Tours(H, S)
    if on("tours"): [say(f"tour {k}:", ", ".join(v)) for k, v in tours.write(T).items()]
    if a.only == "tours": return
    import facts
    F = facts.Facts(H, S, T); d, n = facts.write(F); say(f"building.json: {len(d['facts'])} facts, {len(d['sides'])} directions" + (f"; window views for {n} offices" if n else "")); say("open questions:", facts.questions(F))
    for n in S.notes + T.notes: say("note:", n)


if __name__ == "__main__": main()
