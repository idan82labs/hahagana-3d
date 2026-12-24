"""Shared paths and small helpers of the plants_low pipeline (low planting + indoor plants)."""
import json, os, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]                                  # status/
SCRATCH = Path(os.environ.get("SCRATCH", "/tmp/claude-0/s/725425805060/scratchpad"))
CACHE = Path(os.environ.get("PLANTS_LOW_CACHE", SCRATCH / "plants_low" / "cache"))
SRC, LEAF, CELL = CACHE / "src", CACHE / "leaf", CACHE / "cell"
for d in (SRC, LEAF, CELL): d.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "pipeline/lib"))


def srgb2lin(c):
    c = np.asarray(c, np.float32); return np.where(c <= .04045, c / 12.92, ((np.maximum(c, 0) + .055) / 1.055) ** 2.4)


def lin2srgb(c):
    c = np.asarray(c, np.float32); return np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - .055)


def hexrgb(h):
    return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def lerp(a, b, t): return a + (b - a) * t
