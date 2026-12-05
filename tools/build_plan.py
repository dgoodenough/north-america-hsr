"""Run the study and write the site's data.

    python tools/build_plan.py

For each yearly budget (Texas Transit's high-speed spend per resident across the three countries, and a
quarter, half and twice that), na/plan.simulate builds the network year by year to 2100: the biggest
cities take turns, each line valued at the travel of its own working life (people grow; na/growth.py).
Then, for each plan: the network year by year (km, stations, riders at that year's travel), and the
finished network's loads in 2100, link by link, which set each link's trains. Last, a sensitivity: the
Texas-rate budget at central costs with a continental delivery office's learning, and with Texas's steeper
short-trip penalty.

Writes docs/data/plan.json (the map's data) and study/results.md (the tables the README quotes).
"""
import json
import os
import sys
import time

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from na import plan  # noqa: E402
from na.model import CLASSES, Model, load_params  # noqa: E402

BUDGETS = [("quarter", 0.25), ("half", 0.5), ("texas", 1.0), ("double", 2.0)]
SEATS, LOAD_FACTOR = 400, 0.7
HEADWAYS = [(120, 9), (60, 18), (30, 36), (15, 72), (10, 108), (6, 180), (4, 270), (3, 360)]   # minutes, trains each way over 18 hours
DOUBLE_COST = 1.6   # a double-length train (two units, 800 seats) costs 1.6 times as much a km: one crew, twice the cars (assumption)
LOAD_YEAR = 2100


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


def describe(M, projects):
    """A plan's map and table data: projects, the network year by year, link loads and trains in LOAD_YEAR,
    and its summary."""
    b = M.p["budget"]
    years = list(range(b["start"], b["end"] + 1))
    proj = []
    for n, q in enumerate(projects):
        proj.append({"n": n + 1, "name": plan.name(M, set(q["links"])), "hub": q["hub"], "round": q["round"],
                     "links": q["links"], "start": q["start"], "open": q["open"], "years": q["years"],
                     "ratio": round(q["ratio"], 2), "capital": round(q["capital"] / 1000, 1),
                     "km": round(float(M.track[q["links"]].sum())), "appraise": q["appraise"],
                     "riders": round(q["rail_day"] * 365 / 1e6, 1)})
    rows = []
    for y in years:
        open_ = {i for q in projects if q["open"] <= y for i in q["links"]}
        ev = M.evaluate(open_, year=y) if open_ else {"rail": 0.0}
        spent = sum(q["capital"] * min(1, max(0, (y + 1 - q["start"]) / q["years"])) for q in projects)
        rows.append({"year": y, "km": round(float(M.track[list(open_)].sum())) if open_ else 0,
                     "stations": len(M.stations_of(open_)), "riders": round(ev["rail"] * 365 / 1e6, 1),
                     "spent": round(spent / 1000, 1)})
    built = {i for q in projects for i in q["links"]}
    ev = M.evaluate(built, detail=True, year=LOAD_YEAR)
    load = loads(M, built, ev)
    tr = {i: trains(load[i]) for i in built}
    link_rows = {int(i): {"p": next(n + 1 for n, q in enumerate(projects) if i in q["links"]), "load": round(load[i]),
                          "headway": tr[i][0], "double": tr[i][2] == 2} for i in built}
    used = M.stations_of(built)
    by_c, km_c = {}, {}
    for s in used:
        c = M.st[M.sid[s]]["country"]
        by_c[c] = by_c.get(c, 0) + 1
    for i in built:
        for s in (M.la[i], M.lb[i]):
            c = M.st[M.sid[s]]["country"]
            km_c[c] = km_c.get(c, 0) + float(M.track[i]) / 2
    capital = sum(q["capital"] for q in projects)
    yr = {r["year"]: r for r in rows}
    first = {}
    for q in projects:
        for s in M.stations_of(q["links"]):
            nm = M.sid[s]
            if M.st[nm]["pop"] >= M.p["plan"]["hub_pop"] and nm not in first:
                first[nm] = q["open"]
    hubs = sorted((s for s in M.sid if M.st[s]["pop"] >= M.p["plan"]["hub_pop"]), key=lambda s: -M.st[s]["pop"])
    summary = {"projects": len(projects), "km": round(float(M.track[list(built)].sum())), "stations": len(used),
               "stations_by_country": by_c, "km_by_country": {k: round(v) for k, v in km_c.items()},
               "km_by_terrain": {k: round(sum(M.links[i]["km"][k] * M.p["costs"]["circuity"][k] for i in built)) for k in CLASSES},
               "capital": round(capital / 1000), "done": max((q["open"] for q in projects), default=None),
               "riders_2050": yr[2050]["riders"], "riders_2100": yr[2100]["riders"],
               "air_trips_cut_2100": round(ev["air_trips"] * 365 / 1e6),
               "ratio": round(sum(q["ratio"] * q["capital"] for q in projects) / capital, 2) if capital else None,
               "first_line": {M.st[s]["name"]: first.get(s) for s in hubs}}
    return {"projects": proj, "years": rows, "links": link_rows, "summary": summary}


def run():
    M = Model()
    budget, rate = plan.per_resident_budget(M)
    plans, models = {}, {}
    for k, f in BUDGETS:
        t0 = time.time()
        Mk, P = plan.simulate(budget * f, log=(lambda s: print(s, flush=True)) if k == "texas" else (lambda s: None))
        plans[k] = describe(Mk, P)
        models[k] = Mk
        print(f"{k}: {len(P)} projects in {time.time() - t0:.0f}s", flush=True)
    p2 = load_params()
    p2["costs"]["learning"]["on"] = True
    t0 = time.time()
    M2, P2 = plan.simulate(budget, case="central", p=p2, log=lambda s: None)
    sens = describe(M2, P2)
    main = {i for q in plans["texas"]["projects"] for i in q["links"]}
    sens["summary"]["extra"] = [q["name"] for q in sens["projects"] if not set(q["links"]) <= main][:15]
    print(f"sensitivity: {len(P2)} projects in {time.time() - t0:.0f}s", flush=True)
    p3 = load_params()
    p3["hsr"]["asc_per_ln_km"] = 4.363
    M3, P3 = plan.simulate(budget, p=p3, log=lambda s: None)
    sens3 = describe(M3, P3)
    sens3["summary"]["dropped"] = [q["name"] for q in plans["texas"]["projects"]
                                   if not set(q["links"]) <= {i for x in sens3["projects"] for i in x["links"]}][:15]
    print(f"Texas short-trip slope: {len(P3)} projects", flush=True)

    used = sorted({int(i) for pl in plans.values() for i in pl["links"]})
    links = [{"i": i, "a": M.links[i]["a"], "b": M.links[i]["b"], "path": coords(M, i),
              "km": round(float(M.track[i])), "min": round(float(M.mins[i])),
              "terrain": {k: round(M.links[i]["km"][k]) for k in CLASSES if M.links[i]["km"][k] >= 1},
              "capital": round(float(M.capital[i]) / 1000, 2), "border": round(float(M.border[i]))} for i in used]
    st_used = M.stations_of(used)
    stations = [{"id": M.sid[s], "name": M.st[M.sid[s]]["name"], "country": M.st[M.sid[s]]["country"],
                 "state": M.st[M.sid[s]]["state"], "pop": M.st[M.sid[s]]["pop"], "lat": M.st[M.sid[s]]["lat"],
                 "lon": M.st[M.sid[s]]["lon"], "major": M.st[M.sid[s]]["kind"] == "major"} for s in sorted(st_used)]
    meta = {"budget": round(budget / 1000, 1), "rate": round(rate), "people": M.p["budget"]["population"],
            "budgets": {k: round(budget * f / 1000, 1) for k, f in BUDGETS}, "load_year": LOAD_YEAR,
            "hub_pop": M.p["plan"]["hub_pop"], "floor": M.p["budget"]["floor_ratio"],
            "fits": {k: v for k, v in M.fits.items()}, "candidates": len(plan.candidates(M)), "links": len(M.links),
            "sensitivity": sens["summary"], "texas_slope": sens3["summary"]}
    os.makedirs(os.path.join(ROOT, "docs", "data"), exist_ok=True)
    with open(os.path.join(ROOT, "docs", "data", "plan.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "plans": plans, "links": links, "stations": stations,
                   "hsr": {"stop_min": M.p["hsr"]["stop_min"], "fare_fixed": M.p["hsr"]["fare_fixed"],
                           "fare_per_km": M.p["hsr"]["fare_per_km"]}}, f, separators=(",", ":"))
    write_results(meta, plans, models["texas"])
    print(json.dumps({k: v["summary"] for k, v in plans.items()}, indent=1))
    print(json.dumps(sens["summary"], indent=1))


def write_results(meta, plans, M):
    s = plans["texas"]["summary"]
    L = ["# Results", "", "Written by `tools/build_plan.py`; the numbers the README and the map quote.", "",
         f"## The plan at Texas Transit's rate (${meta['budget']}B a year)", "",
         f"- {s['projects']} projects, {s['km']:,} km of track, {s['stations']} stations "
         f"({', '.join(f'{v} in {k}' for k, v in sorted(s['stations_by_country'].items()))}); "
         f"km by country: {', '.join(f'{k} {v:,}' for k, v in sorted(s['km_by_country'].items()))}",
         f"- ${s['capital']:,}B to build (2025 dollars, high costs, no learning); the last line opens in {s['done']}",
         f"- {s['riders_2050']}M riders a year in 2050, {s['riders_2100']}M in 2100; {s['air_trips_cut_2100']}M fewer air trips a year in 2100",
         f"- the projects' benefit-cost ratios, weighted by capital: {s['ratio']}", "",
         "## Budgets", "",
         f"Texas Transit's high-speed plan spends about ${meta['rate']} a Texan a year; across the three countries' "
         f"{sum(meta['people'].values()) / 1e6:.0f}M people that is ${meta['budget']}B a year.", "",
         "| Budget | $B a year | Projects | km | $B | Last opens | km open 2040 | 2050 | 2075 | Riders 2100 (M) |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for k, _ in BUDGETS:
        x = plans[k]["summary"]
        yr = {r["year"]: r for r in plans[k]["years"]}
        L.append(f"| {k} | {meta['budgets'][k]} | {x['projects']} | {x['km']:,} | {x['capital']:,} | {x['done']} | "
                 f"{yr[2040]['km']:,} | {yr[2050]['km']:,} | {yr[2075]['km']:,} | {x['riders_2100']} |")
    L += ["", "## When each big city's first line opens", "", "| City | " + " | ".join(k for k, _ in BUDGETS) + " |",
          "|---|" + "---|" * len(BUDGETS)]
    for c in s["first_line"]:
        L.append(f"| {c} | " + " | ".join(str(plans[k]["summary"]["first_line"].get(c) or "never") for k, _ in BUDGETS) + " |")
    L += ["", "## Projects at the Texas rate, in the order they start", "",
          "| # | Project | Turn | Starts | Opens | km | $B | Ratio | Riders a year at appraisal (M) |",
          "|---|---|---|---|---|---|---|---|---|"]
    for p in plans["texas"]["projects"]:
        turn = f"{p['hub']} {p['round']}" if p["hub"] else "best left anywhere"
        L.append(f"| {p['n']} | {p['name']} | {turn} | {p['start']} | {p['open']} | {p['km']} | {p['capital']} | {p['ratio']} | {p['riders']} |")
    L += ["", f"## Busiest links in {LOAD_YEAR}", "", "| Link | Riders a day | Trains |", "|---|---|---|"]
    lk = plans["texas"]["links"]
    for i in sorted(lk, key=lambda i: -lk[i]["load"])[:15]:
        l = M.links[i]
        L.append(f"| {M.st[l['a']]['name']} - {M.st[l['b']]['name']} | {lk[i]['load']:,} | every {lk[i]['headway']} min"
                 f"{', double-length' if lk[i]['double'] else ''} |")
    se = meta["sensitivity"]
    L += ["", "## Sensitivity: central costs with learning, Texas rate", "",
          f"{se['projects']} projects, {se['km']:,} km, ${se['capital']:,}B, {se['riders_2100']}M riders a year in 2100, "
          f"last opens {se['done']}. Projects it adds: {', '.join(se['extra']) or 'none'}.", ""]
    s3 = meta["texas_slope"]
    L += ["## Sensitivity: Texas's short-trip penalty (slope 4.363), Texas rate", "",
          f"{s3['projects']} projects, {s3['km']:,} km, ${s3['capital']:,}B, {s3['riders_2100']}M riders a year in 2100, "
          f"last opens {s3['done']}. Main-plan projects it leaves out: {', '.join(s3['dropped']) or 'none'}.", "",
          "| City | first line opens |", "|---|---|"] + [f"| {c} | {y or 'never'} |" for c, y in s3["first_line"].items()] + [""]
    with open(os.path.join(ROOT, "study", "results.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))


if __name__ == "__main__":
    run()
