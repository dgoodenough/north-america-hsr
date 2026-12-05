"""Run the study and write the site's data.

    python tools/build_plan.py

1. The main plan: na/plan.greedy at the main case's costs (high, no learning), best ratio first down to the
   floor ratio.
2. Its timing under the yearly budget (Texas Transit's high-speed spend per resident, scaled to the three
   countries' people) and at a quarter, half and twice that.
3. The finished network's loads, link by link, which set each link's trains (every 30, 60 or 120 minutes)
   and its running cost.
4. A sensitivity: the same search at central costs with a continental delivery office's learning.

Writes docs/data/plan.json (the map's data) and study/results.md (the tables the README quotes).
"""
import json
import math
import os
import sys
import time

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from na import plan  # noqa: E402
from na.model import CLASSES, load_params  # noqa: E402

BUDGETS = [("quarter", 0.25), ("half", 0.5), ("texas", 1.0), ("double", 2.0)]
SEATS, LOAD_FACTOR = 400, 0.7
HEADWAYS = [(120, 9), (60, 18), (30, 36), (15, 72), (10, 108), (6, 180), (4, 270), (3, 360)]   # minutes, trains each way over 18 hours
DOUBLE_COST = 1.6   # a double-length train (two units, 800 seats) costs 1.6 times as much a km: one crew, twice the cars (assumption)


def loads(M, built, ev):
    """Rail trips a day on each built link (both directions), from each pair's fastest path."""
    built = sorted(built)
    stop = M.p["hsr"]["stop_min"]
    w = M.mins[built] + stop
    g = csr_matrix((np.concatenate([w, w]), (np.concatenate([M.la[built], M.lb[built]]),
                                             np.concatenate([M.lb[built], M.la[built]]))), shape=(M.n_st, M.n_st))
    lk = {}
    for i in built:
        lk[(M.la[i], M.lb[i])] = lk[(M.lb[i], M.la[i])] = i
    origins = sorted(set(M.sa[ev["pair_rail"] > 0]))
    _, pred = dijkstra(g, directed=False, indices=origins, return_predecessors=True)
    row = {s: r for r, s in enumerate(origins)}
    load = {i: 0.0 for i in built}
    for k in np.nonzero(ev["pair_rail"] > 0)[0]:
        a, b, t = M.sa[k], M.sb[k], ev["pair_rail"][k]
        r, c = row[a], b
        while c != a:
            q = pred[r, c]
            load[lk[(q, c)]] += t
            c = q
    return load


def trains(load_day):
    """(minutes between trains, trains each way a day, cars: 1 single or 2 double, cost-weighted trains):
    single 400-seat trains up to every 30 minutes, then double-length ones, as busy lines run them."""
    need = load_day / 2 / (SEATS * LOAD_FACTOR)
    for hw, n in HEADWAYS[:3]:
        if need <= n:
            return hw, n, 1, n
    for hw, n in HEADWAYS[2:]:
        if need / 2 <= n:
            return hw, n, 2, n * DOUBLE_COST
    hw, n = HEADWAYS[-1]
    return hw, n, 2, n * DOUBLE_COST


def coords(M, i):
    l = M.links[i]
    a, b = M.st[l["a"]], M.st[l["b"]]
    return [[a["lat"], a["lon"]]] + [list(v) for v in l["via"]] + [[b["lat"], b["lon"]]]


def run():
    t0 = time.time()
    M, queue = plan.greedy(log=lambda s: print(s, flush=True))
    print(f"main plan: {len(queue)} projects in {time.time() - t0:.0f}s", flush=True)
    budget, rate = plan.per_resident_budget(M)
    sched = {k: plan.schedule(M, queue, budget * f)[0] for k, f in BUDGETS}

    # the network year by year at each budget: km open, riders, capital spent
    years = list(range(M.p["budget"]["start"], M.p["budget"]["end"] + 1))
    by_year = {}
    cache = {}
    for k, _ in BUDGETS:
        rows = []
        for y in years:
            open_ = frozenset(i for q, s in zip(queue, sched[k]) if s and s["open"] <= y for i in q["links"])
            if open_ not in cache:
                ev = M.evaluate(set(open_))
                cache[open_] = {"km": round(float(M.track[list(open_)].sum())) if open_ else 0,
                                "riders": round(ev["rail"] * 365 / 1e6, 1),
                                "stations": len(M.stations_of(open_))}
            spent = sum(q["capital"] * min(1, max(0, (y + 1 - s["start"]) / (s["open"] - s["start"])))
                        for q, s in zip(queue, sched[k]) if s)
            rows.append({"year": y, **cache[open_], "spent": round(spent / 1000, 1)})
        by_year[k] = rows

    # the finished network: loads, trains, running cost, and the money
    built = {i for q in queue for i in q["links"]}
    ev = M.evaluate(built, detail=True)
    load = loads(M, built, ev)
    tr = {i: trains(load[i]) for i in built}
    tpd = np.array([tr[i][3] for i in sorted(built)])
    opex = M.opex_year(built, tpd)
    capital = sum(q["capital"] for q in queue)
    pv = M.p["benefits"]["pv_factor"]
    gain = (ev["gain"] + ev["wider"]) * 365 / 1e6
    fares = ev["fares"] * 365 / 1e6
    margin = fares - opex
    ratio = (gain + max(margin, 0)) * pv / (capital + max(-margin, 0) * pv)

    # sensitivity: central costs, learning on
    p2 = load_params()
    p2["costs"]["learning"]["on"] = True
    t0 = time.time()
    M2, q2 = plan.greedy(case="central", p=p2, log=lambda s: None)
    b2 = {i for q in q2 for i in q["links"]}
    ev2 = M2.evaluate(b2)
    s2 = plan.schedule(M2, q2, budget)[0]
    print(f"sensitivity: {len(q2)} projects in {time.time() - t0:.0f}s", flush=True)
    sens = {"projects": len(q2), "km": round(float(M2.track[list(b2)].sum())), "capital": round(sum(q["capital"] for q in q2) / 1000),
            "riders": round(ev2["rail"] * 365 / 1e6), "stations": len(M2.stations_of(b2)),
            "done": max(s["open"] for s in s2 if s), "extra": [plan.name(M2, set(q["links"])) for q in q2
                                                              if not set(q["links"]) <= built][:12]}

    # per-project and per-link records for the map
    proj = []
    for n, q in enumerate(queue):
        proj.append({"n": n + 1, "name": plan.name(M, set(q["links"])), "links": q["links"],
                     "ratio": round(q["ratio"], 2), "capital": round(q["capital"] / 1000, 1),
                     "km": round(float(M.track[q["links"]].sum())), "riders": round(q["rail_day"] * 365 / 1e6, 1),
                     "years": plan.build_years(M, q["links"]),
                     "open": {k: (sched[k][n]["open"] if sched[k][n] else None) for k, _ in BUDGETS}})
    of = {i: n for n, q in enumerate(queue) for i in q["links"]}
    links = []
    for i in sorted(built):
        links.append({"i": int(i), "a": M.links[i]["a"], "b": M.links[i]["b"], "p": of[i] + 1, "path": coords(M, i),
                      "km": round(float(M.track[i])), "min": round(float(M.mins[i])),
                      "terrain": {k: round(M.links[i]["km"][k]) for k in CLASSES if M.links[i]["km"][k] >= 1},
                      "capital": round(float(M.capital[i]) / 1000, 2), "load": round(load[i]), "headway": tr[i][0],
                      "double": tr[i][2] == 2, "border": round(float(M.border[i]))})
    used = M.stations_of(built)
    stations = [{"id": M.sid[s], "name": M.st[M.sid[s]]["name"], "country": M.st[M.sid[s]]["country"],
                 "pop": M.st[M.sid[s]]["pop"], "lat": M.st[M.sid[s]]["lat"], "lon": M.st[M.sid[s]]["lon"],
                 "major": M.st[M.sid[s]]["kind"] == "major"} for s in sorted(used)]
    others = [{"id": s, "name": v["name"], "country": v["country"], "pop": v["pop"], "lat": v["lat"], "lon": v["lon"]}
              for s, v in M.st.items() if M.si[s] not in used]
    by_c = {}
    for s in used:
        c = M.st[M.sid[s]]["country"]
        by_c[c] = by_c.get(c, 0) + 1
    km_c = {}
    for i in built:
        for s in (M.la[i], M.lb[i]):
            c = M.st[M.sid[s]]["country"]
            km_c[c] = km_c.get(c, 0) + float(M.track[i]) / 2
    terr = {k: round(sum(M.links[i]["km"][k] * M.p["costs"]["circuity"][k] for i in built)) for k in CLASSES}
    summary = {"projects": len(queue), "km": round(float(M.track[list(built)].sum())), "stations": len(used),
               "stations_by_country": by_c, "km_by_country": {k: round(v) for k, v in km_c.items()},
               "km_by_terrain": terr, "capital": round(capital / 1000), "riders": round(ev["rail"] * 365 / 1e6),
               "air_trips_cut": round(ev["air_trips"] * 365 / 1e6), "car_vkm_cut": round(ev["car_vkm"] * 365 / 1e9, 1),
               "gain": round(gain / 1000, 1), "fares": round(fares / 1000, 1), "opex": round(opex / 1000, 1),
               "ratio": round(ratio, 2), "budget": round(budget / 1000, 1), "rate": round(rate),
               "people": M.p["budget"]["population"], "budgets": {k: round(budget * f / 1000, 1) for k, f in BUDGETS},
               "done": {k: max((s["open"] for s in sched[k] if s), default=None) for k, _ in BUDGETS},
               "built_by_2100": {k: sum(1 for s in sched[k] if s and s["open"] <= 2100) for k, _ in BUDGETS},
               "sensitivity": sens, "fits": {"gravity": M.fits["gravity"], "air_share": M.fits["air_share"]},
               "candidates": len(M.links)}
    os.makedirs(os.path.join(ROOT, "docs", "data"), exist_ok=True)
    with open(os.path.join(ROOT, "docs", "data", "plan.json"), "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "projects": proj, "links": links, "stations": stations, "others": others,
                   "years": by_year, "hsr": {"stop_min": M.p["hsr"]["stop_min"], "fare_fixed": M.p["hsr"]["fare_fixed"],
                                             "fare_per_km": M.p["hsr"]["fare_per_km"]}},
                  f, separators=(",", ":"))
    write_results(summary, proj, links, by_year, M)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("sensitivity",)}, indent=1))
    print(json.dumps(sens, indent=1))


def write_results(s, proj, links, by_year, M):
    L = ["# Results", "", "Written by `tools/build_plan.py`; the numbers the README and the map quote.", "",
         "## The finished network", "",
         f"- {s['projects']} projects, {s['km']:,} km of track, {s['stations']} stations "
         f"({', '.join(f'{v} in {k}' for k, v in sorted(s['stations_by_country'].items()))})",
         f"- ${s['capital']:,}B to build (2025 dollars, high costs, no learning)",
         f"- {s['riders']}M riders a year at today's travel; {s['air_trips_cut']}M fewer air trips and "
         f"{s['car_vkm_cut']}B fewer car-km a year",
         f"- travellers' gain and wider benefits ${s['gain']}B a year; fares ${s['fares']}B, running costs ${s['opex']}B",
         f"- benefit-cost ratio of the whole network {s['ratio']}", "",
         "## Budgets", "",
         f"Texas Transit's high-speed plan spends about ${s['rate']} a Texan a year; across the three countries' "
         f"{sum(s['people'].values()) / 1e6:.0f}M people that is ${s['budget']}B a year.", "",
         "| Budget | $B a year | Network finished | Projects open by 2100 | km open 2040 | 2050 | 2075 |",
         "|---|---|---|---|---|---|---|"]
    for k, f in BUDGETS:
        yr = {r["year"]: r for r in by_year[k]}
        L.append(f"| {k} | {s['budgets'][k]} | {s['done'][k] if s['built_by_2100'][k] == s['projects'] else 'not by 2100'} | "
                 f"{s['built_by_2100'][k]} of {s['projects']} | {yr[2040]['km']:,} | {yr[2050]['km']:,} | {yr[2075]['km']:,} |")
    L += ["", "## Projects, best ratio first", "", "| # | Project | km | $B | Ratio | Riders a year (M) | Opens (Texas rate) |",
          "|---|---|---|---|---|---|---|"]
    for p in proj:
        L.append(f"| {p['n']} | {p['name']} | {p['km']} | {p['capital']} | {p['ratio']} | {p['riders']} | {p['open']['texas']} |")
    L += ["", "## Busiest links", "", "| Link | Riders a day | Trains |", "|---|---|---|"]
    for l in sorted(links, key=lambda l: -l["load"])[:15]:
        L.append(f"| {M.st[l['a']]['name']} - {M.st[l['b']]['name']} | {l['load']:,} | every {l['headway']} min{', double-length' if l['double'] else ''} |")
    se = s["sensitivity"]
    L += ["", "## Sensitivity: central costs with learning", "",
          f"{se['projects']} projects, {se['km']:,} km, ${se['capital']:,}B, {se['riders']}M riders a year, finished {se['done']}. "
          f"Projects it adds: {', '.join(se['extra']) or 'none'}.", ""]
    with open(os.path.join(ROOT, "study", "results.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))


if __name__ == "__main__":
    run()
