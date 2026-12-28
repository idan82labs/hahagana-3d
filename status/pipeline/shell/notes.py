#!/usr/bin/env python3
"""What the shell had to take by rule because no drawing shows it → work/shell/ask.json, the list of open questions of this stage (PIPELINE.md 3.7).

    SHOWCASE_ROOT=buildings/<id> python3 status/pipeline/shell/notes.py
Only what a visitor would see and what somebody who knows the house can answer: windows and entrance by rule, rooms and parts that had to be left out. Everything else in P["filled"] (depths, mullion lines, open cubicle doors) stays in the log"""
import json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE), str(HERE.parent / "lib"), str(HERE.parent)]
from plans import OWN, ROOT, levels, load_level, plans  # noqa: E402

NUM = r"-?\d+(?:\.\d+)?"
RULES = [  # (what the line of P["filled"] looks like, what is asked, how sure, how to answer)
    (rf"^no windows in the drawing: (\d+) .*\((.*)\)$", lambda m: (f"no window is drawn on this storey: {m[1]} windows and glazed fronts by rule", m[2], .35), "a drawing with the windows (plan or elevation), or `style` in building.json (module, sill, head)"),
    (rf"^no entrance in the drawing: .* at \[({NUM}), ({NUM})\]$", lambda m: ("no door leads into the house: a sliding door by rule", f"sliding door at {m[1]}, {m[2]}", .4), "a line in corrections.json: {\"op\": \"door\", …} at the right place"),
    (r"^(\S+): room without an area left out$", lambda m: (f"room {m[1]} has no area: left out", "no such room", .5), "the outline of the room in corrections.json, or nothing when there is none"),
    (r"^(\S+): outline crossed itself", lambda m: (f"the outline of room {m[1]} crosses itself: its largest part taken", None, .5), "the outline of the room in corrections.json"),
    (r"^(.+): left out, (\w+): (.*)$", lambda m: (f"{m[1]}: could not be built and is left out ({m[2]}: {m[3][:120]})", "nothing there", .2), "a fault of the pipeline, not of the drawing: see report/logs"),
]


def notes():
    Q = []
    for p in plans():
        if not any((ROOT / f"data/plan/{x}.json").exists() for x in {p, *(l["id"] for l in levels() if l["plan"] == p)}): continue  # a roof by rule has no drawing to ask about
        for n, line in enumerate(load_level(p)["filled"]):
            for k, (r, f, answer) in enumerate(RULES):
                m = re.match(r, line)
                if not m: continue
                what, assumed, sure = f(m); at = [float(m[1]), float(m[2])] if k == 1 else None
                Q.append({"id": f"shell-{p}-{n + 1}", "level": p, "what": what, "at": at, "assumed": assumed, "sure": sure, "answer": answer}); break
    return sorted(Q, key=lambda q: q["sure"])


def main():
    if OWN: sys.exit("SHOWCASE_ROOT is not set: STATUS has no open questions of this kind")
    Q = notes(); f = ROOT / "work/shell/ask.json"; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(Q, ensure_ascii=False, indent=1) + "\n"); print(f"{len(Q)} open questions of the shell ({f})")
    for q in Q[:8]: print(f"  {q['level']}: {q['what']}")


if __name__ == "__main__": main()
