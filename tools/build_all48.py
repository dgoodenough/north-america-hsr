"""The cheapest lines that take the go-big plan to all 48 mainland states.

    python tools/build_all48.py survey     # links to the added stations and the terrain along them (a minute)
    python tools/build_all48.py            # after build_plan.py: check that LINES is still the cheapest choice (seconds)

In the states go big misses, every metro area in the travel survey may have a station here, however small (the other
plans stop at 200,000 people, which leaves Montana and Wyoming with none). Delaware and West Virginia have a go-big line running through or past them, so a stop
does (STOPS). For the rest, the go-big network is taken as one point and the cheapest tree of links from it that
touches every missing state is found exactly, as a mixed-integer programme: one unit of flow to each state over
the links bought. HOPS then go on to cities next door: El Paso and Des Moines, which now clear the plan's own bar of
$0.50 for each dollar, and Denver, the biggest US city left without a line, though it returns about $0.20.

Writes data/network/all48.json: stations, links (both kept apart from the rest, so no other plan sees them), the
stops, and the chosen lines.
"""
import csv
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from na import model, terrain  # noqa: E402
from na.geo import km  # noqa: E402
from tools.build_plan import rosy  # noqa: E402

OUT = os.path.join(ROOT, "data", "network", "all48.json")
STATES = ("AL AZ AR CA CO CT DE FL GA ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI "
          "SC SD TN TX UT VT VA WA WV WI WY").split()
MISSING = {"CO", "ID", "MT", "NE", "NM", "SD", "UT", "WY"}      # where metro areas too small for the other plans get a station
HOPS = [("Las Cruces", "El Paso"), ("Rochester, MN", "Des Moines"), ("Fort Collins", "Greeley"), ("Greeley", "Denver")]
LINES = [   # the chosen links and the hops, as lines to build, each from the network outwards
    ["Seattle", "Spokane", "Coeur d'Alene", "Missoula"], ["Las Vegas", "St. George"], ["Tucson", "Las Cruces", "El Paso"],
    ["Rochester, MN", "Des Moines"], ["Rochester, MN", "Sioux Falls"],
    ["Sioux Falls", "Grand Island", "Cheyenne", "Fort Collins", "Greeley", "Denver"],
]
MAX_KM, DETOUR = 700, 1.08
STOPS = [   # (id, station, the two cities on the line that passes)
    ("US37980DE", {"name": "Wilmington, DE", "state": "DE", "pop": 570719, "lat": 39.7366, "lon": -75.5511}, ("Philadelphia", "Baltimore")),
    ("US48260", {"name": "Weirton", "state": "WV", "pop": 116903, "lat": 40.4039, "lon": -80.5763}, ("Pittsburgh", "Columbus, OH")),
]


def one(args):
    a, b, pa, pb = args
    r = terrain.route(pa, pb)
    return r and {"a": a, "b": b, "via": [[round(x, 4) for x in w] for w in r[0]], "km": {k: round(v, 1) for k, v in r[1].items()}}


def survey():
    st, parts, new = model.load_stations(), {}, {}
    with open(os.path.join(ROOT, "data", "zones", "nextgen_zones.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if "NonMSA" not in r["name"] and f"US{r['cbsa']}" not in st:
                parts.setdefault(f"US{r['cbsa']}", []).append(r)
    for key, zs in parts.items():
        big, pop = max(zs, key=lambda z: int(z["pop_2020"])), sum(int(z["pop_2020"]) for z in zs)
        if big["state"] in MISSING:
            lat, lon = (round(sum(float(z[k]) * int(z["pop_2020"]) for z in zs) / pop, 4) for k in ("lat", "lon"))
            new[key] = {"name": big["name"].split(",")[0].split("-")[0], "country": "US", "state": big["state"], "pop": pop,
                        "lat": lat, "lon": lon, "kind": "minor"}
    st = {k: v for k, v in {**st, **new}.items() if v["country"] == "US"}
    at = {k: (v["lat"], v["lon"]) for k, v in st.items()}
    jobs = set()
    for a in new:
        near = [b for b in st if b != a and km(at[a], at[b]) <= MAX_KM]
        for b in near:
            if min((km(at[a], at[c]) + km(at[c], at[b]) for c in near if c != b), default=1e9) > DETOUR * km(at[a], at[b]):
                jobs.add(tuple(sorted((a, b))))
    with Pool(4) as pool:
        links = [r for r in pool.map(one, [(a, b, at[a], at[b]) for a, b in sorted(jobs)]) if r]
    stops = [{"id": i, "station": {**s, "country": "US", "kind": "minor"}, "between": list(b)} for i, s, b in STOPS]
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"stations": new, "links": links, "stops": stops, "lines": LINES}, f, indent=0, ensure_ascii=False)
    print(len(new), "stations,", len(links), "links")


def check():
    d = model.load_all48()
    M = model.Model(p=rosy(), all48=True)
    with open(os.path.join(ROOT, "docs", "data", "plan.json"), encoding="utf-8") as f:
        built = {int(i) for i in json.load(f)["plans"]["big"]["links"]}
    on = M.stations_of(built)
    state = [model.CITY_STATE.get(s, M.st[s]["state"]) if M.st[s]["country"] == "US" else None for s in M.sid]
    need = [s for s in STATES if s not in {state[i] for i in on} | {x["station"]["state"] for x in d["stops"]}]
    node = {i: 0 if i in on else i + 1 for i in range(M.n_st)}      # the go-big network is one point, 0
    stc = M.p["costs"]["station_musd"]
    arcs = []
    for i in range(len(M.links)):
        a, b = int(M.la[i]), int(M.lb[i])
        if state[a] and state[b] and node[a] != node[b]:
            arcs += [(node[u], node[v], i, M.capital[i] + stc[M.st[M.sid[v]]["kind"]]) for u, v in ((a, b), (b, a)) if node[v]]
    A, n = len(arcs), M.n_st + 1
    rows, cols, vals, lo, hi = [], [], [], [], []
    q = 0
    for k, s in enumerate(need):
        flow = A * (k + 1)
        for z, (u, v, _, _) in enumerate(arcs):
            rows += [q + v, q + u, q + n + z, q + n + z]
            cols += [flow + z, flow + z, z, flow + z]
            vals += [1, -1, 1, -1]
        lo += [-1] + [0] * (n - 1 + A)
        hi += [-1] + [1 if state[i] == s and i not in on else 0 for i in range(M.n_st)] + [np.inf] * A
        q += n + A
    size = A * (len(need) + 1)
    r = milp(np.r_[[x[3] for x in arcs], np.zeros(size - A)], integrality=np.r_[np.ones(A), np.zeros(size - A)], bounds=Bounds(0, 1),
             constraints=LinearConstraint(csr_matrix((vals, (rows, cols)), shape=(q, size)), lo, hi))
    assert r.success, r.message
    chosen = {arcs[z][2] for z in range(A) if r.x[z] > 0.5}
    link = {frozenset((M.st[l["a"]]["name"], M.st[l["b"]]["name"])): i for i, l in enumerate(M.links)}
    lines = [link[frozenset(x)] for c in LINES for x in zip(c, c[1:])]
    assert sorted(lines) == sorted(chosen | {link[frozenset(h)] for h in HOPS}), "LINES is out of date"
    print(f"missing: {need}; ${r.fun / 1000:.0f}B before savings from experience")
    for i in sorted(chosen):
        print("  ", M.st[M.links[i]["a"]]["name"], "-", M.st[M.links[i]["b"]]["name"], f"${M.capital[i] / 1000:.1f}B")


if __name__ == "__main__":
    survey() if "survey" in sys.argv else check()
