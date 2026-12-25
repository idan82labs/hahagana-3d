#!/usr/bin/env python3
"""First stage of all texture sets: assets/tex_lo/{albedo,normal,arh}.ktx2, one array layer per set with its levels from 128 px down, and sets.json with their order. The page loads these three files before its
first picture and the full files of assets/tex afterwards (src/render/mat_textures.js).

    status/tools/heavy python3 status/pipeline/textures/small.py            build; once the files in assets/tex are final
    python3 status/pipeline/textures/small.py --check                       do the files still belong to assets/tex? exit 1 when not
    status/tools/heavy python3 status/pipeline/textures/small.py --compare  mean colour and error of every layer against the full files

Normal maps: the levels are cut out of the full files (UASTC blocks, zstd), texel for texel the same. Colour and arh: ETC1S with one code book for all sets, made from the decoded levels of the full files, so that no surface
changes its mean colour when the full set arrives. Needs ktxenc (int/build_native.sh)."""
import concurrent.futures as cf, hashlib, json, os, struct, subprocess, sys
from pathlib import Path
import numpy as np, zstandard

ROOT = Path(__file__).resolve().parents[2]; TEX = Path(os.environ.get("TEXDIR") or ROOT / "assets/tex"); SCRATCH = os.environ.get("SCRATCH", "/tmp/claude-0/s/725425805060/scratchpad")
CACHE = Path(os.environ.get("TEXCACHE", SCRATCH + "/texcache")); ENC = CACHE / "bin/ktxenc"; WORK = CACHE / "small"; OUT = Path(os.environ.get("TEXLO") or ROOT / "assets/tex_lo"); SIZE = 128; KINDS = ("albedo", "normal", "arh")


def sets(): return sorted(d.name for d in TEX.iterdir() if all((d / f"{k}.ktx2").exists() for k in KINDS))


def source(names):
    h = hashlib.sha1()
    for s in names:
        for k in KINDS: h.update(f"{s}/{k}".encode() + hashlib.sha1((TEX / s / f"{k}.ktx2").read_bytes()).digest())
    return h.hexdigest()[:16]


class KTX:
    def __init__(self, path):
        b = self.b = Path(path).read_bytes(); self.head = struct.unpack("<9I", b[12:48]); self.format, self.type_size, self.w, self.h, _, self.layers, self.faces, n, self.scheme = self.head
        do, dl, ko, kl, so, sl = struct.unpack("<4I2Q", b[48:80]); self.dfd = b[do:do + dl]; self.levels = [struct.unpack("<3Q", b[80 + 24 * i:104 + 24 * i]) for i in range(n)]
    def level(self, i): o, n, raw = self.levels[i]; d = self.b[o:o + n]; return zstandard.decompress(d, max_output_size=raw) if self.scheme == 2 else d


def write(path, dfd, size, layers, levels):
    """KTX2 array of UASTC blocks, zstd per level; levels[i] = the blocks of all layers, large to small"""
    z = zstandard.ZstdCompressor(compression_params=zstandard.ZstdCompressionParameters.from_level(22, window_log=23)); packed = [z.compress(l) for l in levels]; n = len(levels); kv = b"KTXwriter\0STATUS small.py\0"; kvd = struct.pack("<I", len(kv)) + kv; kvd += b"\0" * (-len(kvd) % 4)
    at = 80 + 24 * n; do = at; ko = do + len(dfd); o = ko + len(kvd); index = [None] * n
    for i in reversed(range(n)): index[i] = (o, len(packed[i]), len(levels[i])); o += len(packed[i])                    # small levels first
    with open(path, "wb") as f:
        f.write(bytes([0xAB, 0x4B, 0x54, 0x58, 0x20, 0x32, 0x30, 0xBB, 0x0D, 0x0A, 0x1A, 0x0A]) + struct.pack("<9I", 0, 1, size, size, 0, layers, 1, n, 2) + struct.pack("<4I2Q", do, len(dfd), ko, len(kvd), 0, 0))
        for q in index: f.write(struct.pack("<3Q", *q))
        f.write(dfd + kvd); [f.write(packed[i]) for i in reversed(range(n))]


def chains(path, layers=1):
    """images of a raw container of ktxenc: [layer][level] = h x w x 4"""
    d = Path(path).read_bytes(); n = struct.unpack("<I", d[4:8])[0]; o = 8; out = []
    for _ in range(layers):
        q = []
        for _ in range(n): w, h = struct.unpack("<II", d[o:o + 8]); o += 8; q.append(np.frombuffer(d, np.uint8, w * h * 4, o).reshape(h, w, 4)); o += w * h * 4
        out.append(q)
    return out


def decode(src, layers=1):
    WORK.mkdir(parents=True, exist_ok=True); t = WORK / (hashlib.sha1(str(src).encode()).hexdigest()[:12] + ".raw"); p = subprocess.run([str(ENC), "dec", str(src), str(t)], capture_output=True, text=True)
    if p.returncode: sys.exit(f"{src}: {p.stderr}")
    c = chains(t, layers); c = [[l.copy() for l in q if l.shape[0] <= SIZE] for q in c]; t.unlink(); return c


def full(names, k):
    with cf.ThreadPoolExecutor(2) as ex: return [c[0] for c in ex.map(lambda s: decode(TEX / s / f"{k}.ktx2"), names)]


def build():
    names = sets(); OUT.mkdir(parents=True, exist_ok=True); size = {}
    src = [KTX(TEX / s / "normal.ktx2") for s in names]; odd = [s for s, q in zip(names, src) if q.scheme != 2 or q.dfd != src[0].dfd or q.w != q.h]
    if odd: sys.exit(f"normal maps of another kind: {odd}")
    lv = [b"".join(q.level(int(np.log2(q.w / SIZE)) + i) for q in src) for i in range(int(np.log2(SIZE)) + 1)]; write(OUT / ".normal.tmp", src[0].dfd, SIZE, len(names), lv); size["normal"] = (OUT / ".normal.tmp").stat().st_size
    for k in ("albedo", "arh"):
        raw = WORK / f"{k}.raw"; C = full(names, k)
        if k == "albedo": mean = {n: [round(float(v), 4) for v in (lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4))(c[0][..., :3] / 255.).mean((0, 1))] for n, c in zip(names, C)}  # linear; tools/merge-materials.mjs fills in the mean colour of rows that do not state one
        with open(raw, "wb") as f:
            f.write(b"TXR1" + struct.pack("<I", len(C[0])))
            for c in C:
                for l in c: f.write(struct.pack("<II", l.shape[1], l.shape[0]) + l.tobytes())
        p = subprocess.run([str(ENC), "enc", str(raw), str(OUT / f".{k}.tmp"), "--layers", str(len(names)), "--q", os.environ.get("Q", "255"), "--clevel", os.environ.get("CLEVEL", "4")] + (["--srgb"] if k == "albedo" else []), capture_output=True, text=True)
        if p.returncode: sys.exit(p.stderr)
        size[k] = int(p.stdout); raw.unlink()
    for k in KINDS: os.replace(OUT / f".{k}.tmp", OUT / f"{k}.ktx2")
    (OUT / "sets.json").write_text(json.dumps({"size": SIZE, "from": source(names), "sets": names, "mean": mean}) + "\n"); print(f"{len(names)} sets, bytes {size}, together {sum(size.values()) / 1e6:.2f} MB")


def compare():
    names = json.loads((OUT / "sets.json").read_text())["sets"]; lin = lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)
    for k in KINDS:
        A, B = full(names, k), decode(OUT / f"{k}.ktx2", len(names)); worst = []
        for s, a, b in zip(names, A, B):
            m = max(np.abs(x[..., :3].astype(np.float32).mean((0, 1)) - y[..., :3].astype(np.float32).mean((0, 1))).max() for x, y in zip(a, b)); e = [float(np.sqrt(((x[..., :3].astype(np.float32) - y[..., :3]) ** 2).mean())) for x, y in zip(a, b)]
            g = float(np.abs(lin(b[0][..., :3] / 255.).mean((0, 1)) / np.maximum(lin(a[0][..., :3] / 255.).mean((0, 1)), 1e-4) - 1).max()) if k == "albedo" else 0; worst.append((m, e[0], g, s))
        w = np.array([q[:3] for q in worst]); print(f"{k}: mean of a level off by {w[:, 0].mean():.2f} (worst {w[:, 0].max():.2f} {max(worst)[3]}), rms at {SIZE} px {w[:, 1].mean():.2f} (worst {w[:, 1].max():.2f} {max(worst, key=lambda q: q[1])[3]})" + (f", brightness off by {100 * w[:, 2].mean():.2f} % (worst {100 * w[:, 2].max():.2f} % {max(worst, key=lambda q: q[2])[3]})" if k == "albedo" else ""))


if __name__ == "__main__":
    if "--check" in sys.argv:
        i = json.loads((OUT / "sets.json").read_text()) if (OUT / "sets.json").exists() else {}; ok = i.get("sets") == sets() and i.get("from") == source(sets()); print("tex_lo fits assets/tex" if ok else "tex_lo is out of date: run pipeline/textures/small.py"); sys.exit(0 if ok else 1)
    if "--compare" in sys.argv: compare()
    else: build()
