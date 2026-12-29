"""People living near every station, here and abroad -> data/world/people.csv.gz, in squares of 0.05 degrees.

    pip install rasterio && python tools/build_people.py     # reads about 2,200 tiles over the web, a minute or two

From the High Resolution Settlement Layer (Meta and CIESIN, Columbia University; CC BY 4.0), which counts people in
30-metre squares: https://registry.opendata.aws/dataforgood-fb-hrsl/. It has no China, Canada or Morocco.
"""
import csv
import gzip
import json
import math
import os
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np

os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".vrt,.tif", GDAL_HTTP_MAX_RETRY="5", GDAL_HTTP_RETRY_DELAY="2")
import rasterio  # noqa: E402
from rasterio.windows import Window  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "/vsicurl/https://dataforgood-fb-data.s3.amazonaws.com/hrsl-cogs/hrsl_general/hrsl_general-latest.vrt"
REACH_KM, TILE, CELL = 40, 1800, 180      # tiles of half a degree, squares of 0.05, in pixels of an arcsecond


def main():
    with open(os.path.join(ROOT, "data", "world", "cities.csv"), encoding="utf-8") as f:
        spots = [(float(r["lat"]), float(r["lon"])) for r in csv.DictReader(f) if r["country"] not in ("CN", "MA")]
    with open(os.path.join(ROOT, "docs", "data", "plan.json"), encoding="utf-8") as f:
        spots += [(s["lat"], s["lon"]) for s in json.load(f)["stations"]]
    tiles = set()
    for a, o in spots:
        da = REACH_KM / 111.2
        do = da / math.cos(math.radians(a))
        tiles |= {(i, j) for i in range(math.floor((a - da) * 2), math.floor((a + da) * 2) + 1) for j in range(math.floor((o - do) * 2), math.floor((o + do) * 2) + 1)}
    local, got = threading.local(), {}

    def read(t):
        if not hasattr(local, "d"):
            local.d = rasterio.open(URL)
        d, (i, j), n = local.d, t, TILE // CELL
        x = d.read(1, window=Window(round((j / 2 - d.transform.c) * 3600), round((d.transform.f - (i + 1) / 2) * 3600), TILE, TILE))
        x = np.where(np.isfinite(x) & (x > 0), x, 0).reshape(n, CELL, n, CELL).sum((1, 3))
        for r, c in zip(*np.nonzero(x >= 1)):
            got[((i + 1) * 10 - 1 - int(r), j * 10 + int(c))] = float(x[r, c])

    with ThreadPoolExecutor(10) as ex:
        list(ex.map(read, sorted(tiles)))
    rows = defaultdict(list)
    for (i, j), p in sorted(got.items()):
        rows[i].append((j, round(p)))
    with open(os.path.join(ROOT, "data", "world", "people.csv.gz"), "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as z:
        z.write(b"lat,lon,people\n" + "".join(f"{(i + .5) / 20:.3f},{(j + .5) / 20:.3f},{p}\n" for i, r in rows.items() for j, p in r).encode())
    print(len(tiles), "tiles,", len(got), "squares,", round(sum(got.values()) / 1e6), "million people")


if __name__ == "__main__":
    main()
