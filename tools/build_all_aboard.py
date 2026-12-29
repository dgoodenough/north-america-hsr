"""The lines that take the go-big plan to every mainland state and most provinces: to the largest metro area of each it misses.

    python tools/build_all_aboard.py survey     # links to the added stations and the terrain along them (a minute)
    python tools/build_all_aboard.py            # after build_plan.py: check LINES against the choice below (seconds)

A metro area belongs to the state with most of its people, so Delaware's is Philadelphia's, already on the network: a
stop in Wilmington, on the line that passes, serves it (STOPS). ALSO adds Des Moines: go big reaches Iowa only at Davenport,
most of whose metro area is in Illinois, and going through Des Moines to Omaha costs little more.

Canada's provinces count too, if they have more people than Wyoming (577,000), the smallest state, and aren't in the
Maritimes. That leaves out Newfoundland and Labrador and the three territories by size, and so a tunnel to
Newfoundland and a line to Yellowknife. Winnipeg and Saskatoon are the ones go big misses.

How they are joined: the go-big network is taken as one point, and the cheapest tree of links from it that touches every
one of those cities is found exactly, as a mixed-integer programme: one unit of flow to each city over the links
bought. Any metro area in the travel survey in these states may be a stop on the way, however small (the other plans stop
at 200,000 people, which leaves Montana and Wyoming with none).

Writes data/network/all_aboard.json: stations, links (both kept apart from the rest, so no other plan sees them), the
stop, and the lines, in the order they are built: the largest city first.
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

OUT = os.path.join(ROOT, "data", "network", "all_aboard.json")
STATES = ("AL AZ AR CA CO CT DE FL GA ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI "
          "SC SD TN TX UT VT VA WA WV WI WY").split()
MISSING = {"CO", "ID", "MT", "NE", "NM", "SD", "UT", "WY"}      # where metro areas too small for the other plans get a station
ALSO = ["Des Moines"]
WYOMING = 576_851                                        # people, 2020 Census
PROVINCES = {"Ontario": 14_223_942, "Québec": 8_501_833, "British Columbia": 5_000_879, "Alberta": 4_262_635,   # 2021 Census
             "Manitoba": 1_342_153, "Saskatchewan": 1_132_505, "Nova Scotia": 969_383, "New Brunswick": 775_610,
             "Newfoundland and Labrador": 510_550, "Prince Edward Island": 154_331, "Northwest Territories": 41_070,
             "Yukon": 40_232, "Nunavut": 36_858}
MARITIMES = {"Nova Scotia", "New Brunswick", "Prince Edward Island"}
LINES = [   # the chosen links as lines to build, each from the network outwards; the largest city still to reach goes next
    ["Oklahoma City", "Amarillo", "Colorado Springs", "Denver"],
    ["Denver", "Greeley", "Cheyenne", "Logan", "Ogden", "Salt Lake City"],
    ["Rochester, MN", "Des Moines", "Omaha"],
    ["Amarillo", "Albuquerque"],
    ["Fargo", "Winnipeg"],
    ["Logan", "Pocatello", "Boise City"],
    ["Lexington", "Huntington"],
    ["Edmonton", "Saskatoon"],
    ["Omaha", "Sioux Falls"],
    ["Pocatello", "Idaho Falls", "Billings"],
]
MAX_KM, DETOUR = 700, 1.08
STOPS = [   # (id, station, the two cities on the line that passes)
    ("US37980DE", {"name": "Wilmington, DE", "state": "DE", "pop": 570719, "lat": 39.7366, "lon": -75.5511}, ("Philadelphia", "Baltimore")),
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
    d = model.load_all_aboard()
    M = model.Model(p=rosy(), aboard=True)
    with open(os.path.join(ROOT, "docs", "data", "plan.json"), encoding="utf-8") as f:
        built = {int(i) for i in json.load(f)["plans"]["big"]["links"]}
    on = M.stations_of(built)
    state = [model.CITY_STATE.get(s, M.st[s]["state"]) if M.st[s]["country"] != "MX" else None for s in M.sid]
    wanted = STATES + [p for p, n in PROVINCES.items() if n >= WYOMING and p not in MARITIMES]
    need = [s for s in wanted if s not in {state[i] for i in on} | {x["station"]["state"] for x in d["stops"]}]
    target = [max((i for i in range(M.n_st) if state[i] == s), key=lambda i: M.st[M.sid[i]]["pop"]) for s in need]
    target += [i for i in range(M.n_st) if M.st[M.sid[i]]["name"] in ALSO]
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
    for k, t in enumerate(target):
        flow = A * (k + 1)
        for z, (u, v, _, _) in enumerate(arcs):
            rows += [q + v, q + u, q + n + z, q + n + z]
            cols += [flow + z, flow + z, z, flow + z]
            vals += [1, -1, 1, -1]
        ends = [-1] + [int(i == t) for i in range(M.n_st)]
        lo += ends + [0] * A
        hi += ends + [np.inf] * A
        q += n + A
    size = A * (len(target) + 1)
    r = milp(np.r_[[x[3] for x in arcs], np.zeros(size - A)], integrality=np.r_[np.ones(A), np.zeros(size - A)], bounds=Bounds(0, 1),
             constraints=LinearConstraint(csr_matrix((vals, (rows, cols)), shape=(q, size)), lo, hi))
    assert r.success, r.message
    chosen = {arcs[z][2] for z in range(A) if r.x[z] > 0.5}
    link = {frozenset((M.st[l["a"]]["name"], M.st[l["b"]]["name"])): i for i, l in enumerate(M.links)}
    lines = [link[frozenset(x)] for c in LINES for x in zip(c, c[1:])]
    assert sorted(lines) == sorted(chosen), "LINES is out of date"
    print(f"{[M.st[M.sid[i]]['name'] for i in target]}; ${r.fun / 1000:.0f}B before savings from experience")
    for i in sorted(chosen):
        print("  ", M.st[M.links[i]["a"]]["name"], "-", M.st[M.links[i]["b"]]["name"], f"${M.capital[i] / 1000:.1f}B")


if __name__ == "__main__":
    survey() if "survey" in sys.argv else check()
