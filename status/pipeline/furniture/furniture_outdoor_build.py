"""Rebuild everything of the outdoor and clinic furniture: python3 furniture_outdoor_build.py [--check]
materials fragment -> 22 GLB files + data/furniture.d/furniture_outdoor.json -> automatic checks. One generator after the other, because they share the json.
Contact sheets: ../../tools/heavy node furniture_outdoor_sheet.mjs --ids cafe_chair,exam_bed --views f,b --out x.png"""
import subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(name, *a):
    r = subprocess.run([sys.executable, str(HERE / f"furniture_outdoor_{name}.py"), *a], cwd=HERE).returncode
    if r: sys.exit(f"furniture_outdoor_{name}.py failed ({r})")


if __name__ == "__main__":
    if "--check" not in sys.argv:
        for n in ("materials", "cafe", "roof", "terrace", "clinic", "dental"): run(n)
    run("qa")
