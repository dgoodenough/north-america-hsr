"""Candidate high-speed links between neighbouring stations, with the terrain along each.

    python tools/build_links.py

A link joins two stations up to MAX_KM apart unless a third station lies nearly on the way (going
through it is at most DETOUR longer than the direct line: then the link is two links through it). Each link's
route is the straight line or, where that crosses open water, a detour round it (na/terrain.route); a link
with no such detour is left out. South Florida's are drawn by hand round protected land (ROUTES). Then, shortest
first, any pair left out for a third station still more than GAP times its direct distance apart over the links
kept is put back: two neighbours can each rule out the other's link to a far city (Provo and Salt Lake City to
Denver). Writes data/network/links.json. About four minutes on four cores.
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
MIAMI, NAPLES, CAPE_CORAL, NORTH_PORT, LAKELAND, PORT_ST_LUCIE, PALM_BAY = (
    "US33100", "US34940", "US15980", "US35840", "US29460", "US38940", "US37340")
# South Florida goes round the Everglades, Big Cypress, Lake Okeechobee and the parks (data/network/florida_protected.json).
# None: no way round worth having, so Miami's trains go up the Atlantic coast, as Brightline's do
ROUTES = {
    (MIAMI, LAKELAND): None, (MIAMI, CAPE_CORAL): None, (MIAMI, NAPLES): None, (PORT_ST_LUCIE, NAPLES): None,
    (MIAMI, NORTH_PORT): None, (CAPE_CORAL, PALM_BAY): None,
    (LAKELAND, PALM_BAY): [(28.17, -81.42)],
    (MIAMI, PORT_ST_LUCIE): [(26.288, -80.232), (26.368, -80.19), (26.76, -80.15), (26.88, -80.13), (26.99, -80.19),
                             (27.1, -80.25)],
    (PORT_ST_LUCIE, PALM_BAY): [(27.624, -80.49), (27.816, -80.49)],
    (LAKELAND, PORT_ST_LUCIE): [(27.808, -81.182), (27.56, -80.894)],
    (LAKELAND, CAPE_CORAL): [(26.808, -81.75)],
    (NORTH_PORT, CAPE_CORAL): [(27.144, -82.406), (26.968, -82.014), (26.808, -81.966), (26.672, -81.822)],
    (CAPE_CORAL, PORT_ST_LUCIE): [(26.832, -81.598), (26.992, -81.494), (27.04, -81.446), (27.112, -81.254),
                                  (27.112, -81.214), (27.272, -80.894)],
}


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


def by_hand(a, b, pa, pb):
    """A ROUTES link's (waypoints, {class: km}), from a to b."""
    way = ROUTES[a, b] if (a, b) in ROUTES else ROUTES[b, a] and ROUTES[b, a][::-1]
    if way is None:
        return None
    pts = [pa, *way, pb]
    legs = [terrain.profile(p, q)[0] for p, q in zip(pts, pts[1:])]
    return way, {k: sum(leg[k] for leg in legs) for k in terrain.CLASSES}


def one(args):
    a, b, pa, pb = args
    r = by_hand(*args) if (a, b) in ROUTES or (b, a) in ROUTES else terrain.route(pa, pb)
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
