#!/usr/bin/env python3
"""Stage `site`: surroundings of a house of which only the plans are known (status/PIPELINE.md, section 4; README.md beside this file).

    SHOWCASE_ROOT=buildings/ID python3 status/pipeline/plot/run.py [--only ground|houses|things] [--list]
"""
import argparse, time

from base import *                                                                                          # noqa: F401,F403

STEPS = ("ground", "houses", "things")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("--only", choices=STEPS); p.add_argument("--list", action="store_true"); a = p.parse_args()
    if a.list: print("\n".join(STEPS)); return
    other()
    from osm import credit, surroundings
    t0 = time.time(); H = House(); T = surroundings(H); say = lambda *q: print(f"[{time.time() - t0:5.1f} s]", *q, flush=True); say(f"{H.id}: {'map' if T.kind == 'osm' else 'rules'}, plot {T.P[2] - T.P[0]:.0f} x {T.P[3] - T.P[1]:.0f} m, streets {'+'.join(T.street)}, parking {'+'.join(T.parking) or '-'}, shown corner {T.A}{T.Bs}")
    if a.only in (None, "ground"):
        from ground import Ground
        say(Ground(T).save())
    if a.only in (None, "houses"):
        import houses
        say(houses.build(T))
    if a.only in (None, "things"):
        from things import Dress
        from ground import Ground
        import houses, ways
        T.solids = houses.solids(T)
        G_ = Ground(T, mesh=False); D = Dress(T, G_); say(D.save()); say("traffic: paths, cars", ways.traffic(T, G_), "walk", ways.walk(T, G_), "obstacles, houses", ways.obstacles(T, D)); ways.manifest(T); ways.layout(T); credit(T); say("open questions:", ways.questions(T))


if __name__ == "__main__": main()
