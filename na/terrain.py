"""Terrain along a straight link, from elevation tiles (Mapzen / AWS Terrain Tiles, Terrarium PNG
encoding, zoom ZOOM: about 600 m pixels at 0 degrees, 450 m at 40 degrees) and Natural Earth's lakes.

A link is cut into SEG_KM segments; each segment's relief is the highest minus the lowest elevation
sampled on the line and OFFSET_KM to each side of it, and it is classed

  water     the centre line is off Natural Earth's land (open sea) or in a large lake, for over half the segment
            (never the first or last segment: a station is in its city, though a metro's people-weighted
            centre can fall on a lakeshore, as Provo's on Utah Lake)
  mountain  relief of MOUNTAIN_M or more: tunnels, viaducts, long grades
  rolling   relief of ROLLING_M or more: cuts, fills and bridges
  flat      everything else

Tiles are cached in data/raw/terrain/ (fetched once; the cache is not in git).
"""
import io
import math
import os
import urllib.request
import zipfile

import numpy as np
import shapefile
from PIL import Image

from na.geo import along, km, offset

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "data", "raw", "terrain")
URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
ZOOM = 8
SEG_KM = 5.0
STEP_KM = 1.25
OFFSET_KM = 2.5
ROLLING_M = 60
MOUNTAIN_M = 250
LAKE_SCALERANK = 5          # Natural Earth lakes at least this prominent (the Great Lakes, Pontchartrain, Winnipeg ...)
CLASSES = ("flat", "rolling", "mountain", "water")

_tiles = {}
_lakes = None
_land = None


def _tile(x, y):
    key = (x, y)
    if key not in _tiles:
        path = os.path.join(CACHE, f"{ZOOM}_{x}_{y}.png")
        for attempt in range(3):
            if not os.path.exists(path):
                os.makedirs(CACHE, exist_ok=True)
                tmp = f"{path}.{os.getpid()}.tmp"
                urllib.request.urlretrieve(URL.format(z=ZOOM, x=x, y=y), tmp)
                os.replace(tmp, path)   # atomic: another worker never reads half a tile
            try:
                a = np.asarray(Image.open(path).convert("RGB"), dtype=np.float64)
                break
            except OSError:
                os.remove(path)
        else:
            raise OSError(f"tile {ZOOM}/{x}/{y} won't load")
        _tiles[key] = a[:, :, 0] * 256 + a[:, :, 1] + a[:, :, 2] / 256 - 32768
    return _tiles[key]


def elevation(lat, lon):
    """Metres above sea level (negative at sea), nearest pixel."""
    n = 2 ** ZOOM
    xf = (lon + 180) / 360 * n
    lr = math.radians(lat)
    yf = (1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n
    x, y = int(xf), int(yf)
    t = _tile(x, y)
    return float(t[min(255, int((yf - y) * 256)), min(255, int((xf - x) * 256))])


def _load_lakes():
    global _lakes
    if _lakes is None:
        z = zipfile.ZipFile(os.path.join(ROOT, "data", "raw", "ne_10m_lakes.zip"))
        rd = shapefile.Reader(**{k: io.BytesIO(z.read(f"ne_10m_lakes.{k}")) for k in ("shp", "dbf", "shx")})
        fields = [f[0] for f in rd.fields[1:]]
        _lakes = []
        for sr in rd.shapeRecords():
            rec = dict(zip(fields, sr.record))
            if rec.get("scalerank", 99) > LAKE_SCALERANK:
                continue
            pts, parts = sr.shape.points, list(sr.shape.parts) + [len(sr.shape.points)]
            rings = [np.array(pts[parts[i]:parts[i + 1]]) for i in range(len(parts) - 1)]
            _lakes.append((sr.shape.bbox, rings))
    return _lakes


def _in_ring(x, y, ring):
    xs, ys = ring[:, 0], ring[:, 1]
    x2, y2 = np.roll(xs, -1), np.roll(ys, -1)
    cross = ((ys > y) != (y2 > y)) & (x < (x2 - xs) * (y - ys) / np.where(y2 - ys == 0, 1e-12, y2 - ys) + xs)
    return bool(np.count_nonzero(cross) % 2)


def _load_land():
    global _land
    if _land is None:
        z = zipfile.ZipFile(os.path.join(ROOT, "data", "raw", "ne_50m_land.zip"))
        rd = shapefile.Reader(**{k: io.BytesIO(z.read(f"ne_50m_land.{k}")) for k in ("shp", "dbf", "shx")})
        _land = []
        for sh in rd.shapes():
            x0, y0, x1, y1 = sh.bbox
            if x1 < -170 or x0 > -45 or y1 < 5 or y0 > 75:
                continue
            pts, parts = sh.points, list(sh.parts) + [len(sh.points)]
            _land.append((sh.bbox, [np.array(pts[parts[i]:parts[i + 1]]) for i in range(len(parts) - 1)]))
    return _land


def at_sea(lat, lon):
    """Off Natural Earth's land (1:50m)."""
    for (x0, y0, x1, y1), rings in _load_land():
        if x0 <= lon <= x1 and y0 <= lat <= y1 and sum(_in_ring(lon, lat, r) for r in rings) % 2:
            return False
    return True


def in_lake(lat, lon):
    for (x0, y0, x1, y1), rings in _load_lakes():
        if x0 <= lon <= x1 and y0 <= lat <= y1:
            inside = sum(_in_ring(lon, lat, r) for r in rings)   # holes (islands) flip it back
            if inside % 2:
                return True
    return False


BRIDGE_KM = 3.0                       # open water a link may bridge
DETOUR_KM = (8, 15, 25, 40, 60, 90)   # a waypoint this far to either side of the midpoint, to get round water
WEIGHT = {"flat": 1.0, "rolling": 1.5, "mountain": 3.5, "water": 6.0}   # relative cost per km, to pick a detour


def weight(prof):
    return sum(WEIGHT[k] * v for k, v in prof.items())


def route(a, b):
    """(waypoints, {class: km}) for a link from a to b: the straight line, or, where it crosses more than
    BRIDGE_KM of open water, the cheapest detour (by WEIGHT) through one waypoint beside it (a third, half or
    two thirds of the way), trying the nearer offsets first and keeping the cheapest among the first offset
    distance that works and the next one; None if no detour does."""
    prof, _ = profile(a, b)
    if prof["water"] <= BRIDGE_KM:
        return [], prof
    best, found = None, None
    for d in DETOUR_KM:
        for f in (0.5, 0.3, 0.7):
            m = along(a, b, f)
            for side in (-1, 1):
                w = offset(m, b, d, side)
                p1, _ = profile(a, w)
                if p1["water"] > BRIDGE_KM:
                    continue
                p2, _ = profile(w, b)
                tot = {k: p1[k] + p2[k] for k in p1}
                if tot["water"] <= BRIDGE_KM and (best is None or weight(tot) < weight(best[1])):
                    best = ([w], tot)
        if best:
            if found is not None:
                return best
            found = d
    return best


def profile(a, b):
    """{class: km} along the straight link from a to b, and the segments' classes in order."""
    L = km(a, b)
    n = max(1, int(math.ceil(L / SEG_KM)))
    out = {c: 0.0 for c in CLASSES}
    seq = []
    for i in range(n):
        f0, f1 = i / n, (i + 1) / n
        k = max(2, int(math.ceil((f1 - f0) * L / STEP_KM)) + 1)
        elev, wet = [], 0
        for j in range(k):
            f = f0 + (f1 - f0) * j / (k - 1)
            p = along(a, b, f)
            q = along(a, b, min(1.0, f + 0.001)) if f < 1 else b
            e = elevation(*p)
            if (e <= 5 and at_sea(*p)) or in_lake(*p):   # below sea level on land is not sea (the Imperial Valley)
                wet += 1
            elev.append(max(e, 0.0))   # sea depth is not relief
            for side in (-1, 1):
                elev.append(max(0.0, elevation(*offset(p, q if f < 1 else along(a, b, 0.999), OFFSET_KM, side))))
        relief = max(elev) - min(elev)
        end = (i == 0 or i == n - 1) and n > 2   # a station sits in its city, even where its centre is a lakeshore
        cls = "water" if wet * 2 > k and not end else "mountain" if relief >= MOUNTAIN_M else "rolling" if relief >= ROLLING_M else "flat"
        out[cls] += L / n
        seq.append(cls)
    return out, seq
