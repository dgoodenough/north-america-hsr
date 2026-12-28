"""Candidate high-speed links between neighbouring stations, with the terrain along each.

    python tools/build_links.py

A link joins two stations up to MAX_KM apart unless a third station lies nearly on the way (going
through it is at most DETOUR longer than the direct line: then the link is two links through it). Each link's
route is the straight line or, where that crosses open water, a detour round it (na/terrain.route); a link
with no such detour is left out. Then, shortest first, any pair left out for a third station still more than
GAP times its direct distance apart over the links kept is put back: two neighbours can each rule out the
other's link to a far city (Provo and Salt Lake City to Denver). Writes data/network/links.json.
"""
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
from scipy.sparse import lil_matrix
from scipy.sparse.csgraph import dijkstra

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from na import model, terrain  # noqa: E402
from na.geo import km  # noqa: E402

MAX_KM = 650
DETOUR = 1.10
GAP = 1.25


def neighbours(st):
    """(pairs to link, pairs left out for a station on the way, distances)."""
    ids = list(st)
    pts = [(st[i]["lat"], st[i]["lon"]) for i in ids]
    n = len(ids)
    D = np.array([[km(pts[i], pts[j]) for j in range(n)] for i in range(n)])
    pairs, out = [], []
    for i in range(n):
        for j in range(i + 1, n):
            if D[i, j] > MAX_KM:
                continue
            via = D[i] + D[j]
            via[[i, j]] = np.inf
            if via.min() > DETOUR * D[i, j]:
                pairs.append((ids[i], ids[j]))
            else:
                out.append((D[i, j], ids[i], ids[j]))
    return pairs, sorted(out)


def one(args):
    a, b, pa, pb = args
    r = terrain.route(pa, pb)
    if r is None:
        return None
    way, prof = r
    return {"a": a, "b": b, "via": [[round(x, 4) for x in w] for w in way],
            "km": {k: round(v, 1) for k, v in prof.items()}}


def main():
    st = model.load_stations()
    pairs, left = neighbours(st)
    print(f"{len(pairs)} neighbouring pairs; sampling terrain ...", flush=True)
    jobs = [(a, b, (st[a]["lat"], st[a]["lon"]), (st[b]["lat"], st[b]["lon"])) for a, b in pairs]
    with Pool(8) as pool:
        res = pool.map(one, jobs, chunksize=4)
    links = [r for r in res if r]
    dropped = len(pairs) - len(links)
    ix = {s: i for i, s in enumerate(st)}
    A = lil_matrix((len(ix), len(ix)))
    for l in links:
        A[ix[l["a"]], ix[l["b"]]] = sum(l["km"].values())
    back = 0
    for d, a, b in left:
        if dijkstra(A.tocsr(), directed=False, indices=ix[a], limit=GAP * d)[ix[b]] <= GAP * d:
            continue
        r = one((a, b, (st[a]["lat"], st[a]["lon"]), (st[b]["lat"], st[b]["lon"])))
        if r:
            links.append(r)
            A[ix[a], ix[b]] = sum(r["km"].values())
            back += 1
    os.makedirs(os.path.join(ROOT, "data", "network"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "network", "links.json"), "w", encoding="utf-8") as f:
        json.dump({"links": links}, f, indent=0)
    tot = {k: sum(l["km"][k] for l in links) for k in terrain.CLASSES}
    print(f"{len(links)} links kept ({dropped} cross open water with no detour; {back} put back); km by terrain:",
          {k: round(v) for k, v in tot.items()}, f"; {sum(1 for l in links if l['via'])} with a detour")


if __name__ == "__main__":
    main()
