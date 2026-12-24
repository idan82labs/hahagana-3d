"""Coordinate frames of the STATUS model (see CONTRACT.md section 1).

B  = building frame, metres (x along Bar-Yehuda facade, y plan-up, z up)
EN = local east/north metres around the survey origin
px = pixels of a brochure page rasterised with `pdftoppm -r 300`
"""
import json, math, os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_F = json.loads((ROOT / "data/frames.json").read_text())
_REG = {int(k): v for k, v in json.loads((ROOT / "data/plan/registration.json").read_text()).items()}
LEVELS = json.loads((ROOT / "data/levels.json").read_text())
FFL = {l["id"]: l["ffl"] for l in LEVELS["levels"]}

_bx = math.radians(_F["building_frame"]["x_bearing_deg"])
_by = math.radians(_F["building_frame"]["y_bearing_deg"])
_E0, _N0 = _F["origin_local_EN"]
_OX, _OY = _F["plan_pixels"]["origin_px"]
_M = _F["plan_pixels"]["m_per_px"]


def b2en(x, y):
    return (_E0 + x * math.sin(_bx) + y * math.sin(_by), _N0 + x * math.cos(_bx) + y * math.cos(_by))


def en2b(e, n):
    de, dn = e - _E0, n - _N0
    return (de * math.sin(_bx) + dn * math.cos(_bx), de * math.sin(_by) + dn * math.cos(_by))


def en2itm(e, n):
    o = _F["local_EN_origin"]
    return e + o["itm_E0"], n + o["itm_N0"]


def itm2en(E, N):
    o = _F["local_EN_origin"]
    return E - o["itm_E0"], N - o["itm_N0"]


_tr = {}


def ll2b(lon, lat):
    """WGS84 lon/lat -> B"""
    from pyproj import Transformer
    if "f" not in _tr:
        _tr["f"] = Transformer.from_crs(4326, 2039, always_xy=True)
    return en2b(*itm2en(*_tr["f"].transform(lon, lat)))


def b2ll(x, y):
    from pyproj import Transformer
    if "i" not in _tr:
        _tr["i"] = Transformer.from_crs(2039, 4326, always_xy=True)
    return _tr["i"].transform(*en2itm(*b2en(x, y)))


def bearing2b(deg):
    """compass bearing -> unit vector in B"""
    a = math.radians(deg)
    e, n = math.sin(a), math.cos(a)
    return (e * math.sin(_bx) + n * math.cos(_bx), e * math.sin(_by) + n * math.cos(_by))


def px2b(page, u, v):
    """300-dpi page pixel -> B (metres)"""
    r = _REG[page]
    U, V = (u - r["tx"]) / r["s"], (v - r["ty"]) / r["s"]
    return (U - _OX) * _M, (_OY - V) * _M


def b2px(page, x, y):
    r = _REG[page]
    U, V = x / _M + _OX, _OY - y / _M
    return U * r["s"] + r["tx"], V * r["s"] + r["ty"]


def m_per_px(page):
    return _M / _REG[page]["s"]


def b2three(x, y, z=0.0):
    return (x, z, -y)


if __name__ == "__main__":
    e, n = b2en(71, 0)
    x, y = en2b(e, n)
    assert abs(x - 71) < 1e-9 and abs(y) < 1e-9
    print("B(71,0) = EN", (round(e, 2), round(n, 2)), "lon/lat", b2ll(71, 0), "north in B", bearing2b(0))
    for p in _REG:
        u, v = b2px(p, 71, 0)
        assert max(abs(a - b) for a, b in zip(px2b(p, u, v), (71, 0))) < 1e-6
    print("frames ok")
