"""Run the study and write the site's data.

    python tools/build_plan.py            # every plan, about an hour and a half on four cores
    python tools/build_plan.py KEY ...    # only simulate these (PLAN_WORKERS=1 to run several at once), then --reuse
    python tools/build_plan.py --reuse    # rewrite the outputs from the last runs (data/raw/runs/)

Plans: the main budget, half of Texas Transit's high-speed spend per resident across the three countries, which
spreads the lines worth building over most of the century; go big, at twice that, with everything within reason
going rail's way (params.json rosy); and all 48, which is go big plus the cheapest lines to the mainland states it
misses, built with the money it leaves (tools/build_all48.py). Then the main plan again with travellers keener or
cooler on trains by the fit's error (study/calibrate.md), with lines half as dear again, and at central costs with a
continental delivery office's learning. A line of the main plan is as sure as the number of these versions that also
build it.

For each plan: the network year by year (km, stations, riders at that year's travel), the finished network's
loads and trains in 2100, and what the whole programme returns: every line's benefits, fares and running costs
for 50 years from its opening, over what it costs to build, all discounted to the start.

Writes docs/data/plan.json (the map's data) and study/results.md (the tables the README quotes).
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from na import plan  # noqa: E402
from na.model import CITY_STATE, CLASSES, Model, load_all48, load_params  # noqa: E402

RUNS = os.path.join(ROOT, "data", "raw", "runs")
BUDGETS = [("main", 0.5), ("big", 1.0), ("all48", 1.0)]   # shares of Texas Transit's spend a resident
TITLE = {"main": "Main Plan", "big": "Go Big", "all48": "All 48"}
MAIN = dict(BUDGETS)["main"]
LOAD_YEAR, LIFE = 2100, 50


def rosy():
    """The go-big case's settings: params.json rosy merged over the rest."""
    def merge(a, b):
        for k, v in b.items():
            if isinstance(v, dict) and isinstance(a.get(k), dict):
                merge(a[k], v)
            else:
                a[k] = v
    p = load_params()
    merge(p, {k: v for k, v in p.pop("rosy").items() if not k.startswith("_")})
    return p


def versions():
    """{key: (title, parameters, cost case)} of the sensitivities, all at the main budget."""
    def edit(change):
        p = load_params()
        change(p)
        return p
    err = load_params()["hsr"]["asc_error"]
    return {
        "keen": ("Travellers keener on trains", edit(lambda p: p["hsr"].update(asc_vs_car=p["hsr"]["asc_vs_car"] + err)), None),
        "cool": ("Travellers cooler on trains", edit(lambda p: p["hsr"].update(asc_vs_car=p["hsr"]["asc_vs_car"] - err)), None),
        "dear": ("Lines cost half as much again", edit(lambda p: p["costs"].update(multiplier=1.5)), None),
        "cheap": ("Central costs, falling with experience", edit(lambda p: p["costs"]["learning"].update(on=True)), "central"),
    }


def reach_all48(P, per_year):
    """Go big's projects and, with the money they leave, the lines to the states they miss (tools/build_all48.py):
    best return first, each opening no sooner than the line it leaves from. Returns (Model, projects)."""
    M, extra = Model(p=rosy(), all48=True), load_all48()
    left = plan.allowance(M, per_year)
    for q in P:
        for y in range(q["start"], q["open"]):
            left[y] -= q["capital"] / q["years"]
    link = {frozenset((M.st[l["a"]]["name"], M.st[l["b"]]["name"])): i for i, l in enumerate(M.links)}
    todo = [[link[frozenset(x)] for x in zip(c, c[1:])] for c in extra["lines"]]
    committed, P = plan.committed_links(M), list(P)
    while todo:
        at, options = {}, []        # at: when each station so far gets its first line
        for i, y in [*committed.items(), *((i, q["open"]) for q in P for i in q["links"])]:
            for s in (int(M.la[i]), int(M.lb[i])):
                at[s] = min(y, at.get(s, 9999))
        for links in todo:
            joins = min((at[s] for s in (int(M.la[links[0]]), int(M.lb[links[0]])) if s in at), default=None)
            if joins is None:
                continue
            by = plan.build_years(M, links)
            for t in range(max(joins - by, M.p["budget"]["start"]), M.p["budget"]["end"] - by + 1):
                built = set(committed) | {i for q in P if q["start"] <= t for i in q["links"]}
                cap = M.capital_of(links, built, float(M.track[list(built - set(committed))].sum()))
                if all(left[y] >= cap / by for y in range(t, t + by)):
                    v = plan.value(M, built, set(links), plan.appraisal_year(M, t, by), {}, frozenset(committed))
                    options.append((v, t, by, links))
                    break
        v, t, by, links = max(options, key=lambda x: x[0][0])
        for y in range(t, t + by):
            left[y] -= v[1] / by
        P.append({"links": sorted(links), "ratio": v[0], "capital": v[1], "gain": v[2], "margin": v[3], "rail_day": v[4], "start": t,
                  "open": t + by, "years": by, "appraise": plan.appraisal_year(M, t, by), "hub": "all 48", "round": None})
        todo.remove(links)
    return M, sorted(P, key=lambda q: q["start"])


def add_stops(M, got):
    """Stations on lines that already pass: a station's cost, opening with the line. They are left out of the ridership
    model, so their riders are not counted and through trains are not slowed."""
    cost = M.p["costs"]["station_musd"]["minor"] * M.p["costs"]["learning"]["floor"] / 1000
    s, stops = got["summary"], []
    for x in load_all48()["stops"]:
        i = next(i for i in got["links"] if {M.st[M.links[i][e]]["name"] for e in "ab"} == set(x["between"]))
        year = got["first"][x["id"]] = got["links"][i]["open"]
        for r in got["years"]:
            if r["year"] >= year:
                r["stations"] += 1
                r["spent"] = round(r["spent"] + cost, 1)
        stops.append({"id": x["id"], "link": i})
        s["stations"] += 1
        s["stations_by_country"]["US"] += 1
    s["capital"] = round(got["years"][-1]["spent"])
    got["stops"] = stops


def projects_of(key, per_year, p=None, case=None):
    """The plan's projects, simulated, or read back with --reuse."""
    path = os.path.join(RUNS, f"{key}.json")
    if "--reuse" in sys.argv and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return Model(p=p, case=case), json.load(f)
    t0 = time.time()
    M, P = plan.simulate(per_year, p=p, case=case, log=(lambda s: print(s, flush=True)) if key == "main" else (lambda s: None), workers=int(os.environ.get("PLAN_WORKERS", 4)))
    P = [{k: (float(v) if hasattr(v, "dtype") else [int(i) for i in v] if k == "links" else v) for k, v in q.items()} for q in P]
    os.makedirs(RUNS, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(P, f)
    print(f"{key}: {len(P)} projects in {time.time() - t0:.0f}s", flush=True)
    return M, P


def programme(M, P, by_year, given):
    """Dollars back for each dollar spent, over the whole programme, on top of the lines others build. After
    LOAD_YEAR nothing grows. A line counts for LIFE years: a year's benefits are scaled by the share, by cost, of
    the lines opened so far that are still within theirs."""
    b, year = M.p["budget"], M.p["budget"]["start"]
    d = 1 + b["discount"]
    spent = sum(q["capital"] / q["years"] * d ** -(y - year) for q in P for y in range(q["start"], q["open"]))
    back = 0.0
    for y in range(min(q["open"] for q in P), max(q["open"] for q in P) + LIFE):
        opened = [q for q in P if q["open"] <= y]
        alive = sum(q["capital"] for q in opened if y < q["open"] + LIFE) / sum(q["capital"] for q in opened)
        with_, without = by_year[min(y, LOAD_YEAR)], given[min(y, LOAD_YEAR)]
        net = [((e["gain"] + e["wider"] + e["fares"]) * 365 / 1e6 - e["opex"]) for e in (with_, without)]
        back += alive * (net[0] - net[1]) * d ** -(y - year)
    return back / spent


def describe(M, P):
    """A plan's map and table data: projects, the network year by year, link loads and trains, and its summary."""
    b, pl = M.p["budget"], M.p["plan"]
    years = range(b["start"], b["end"] + 1)
    others = plan.committed_links(M)
    proj = [{"n": n + 1, "name": plan.name(M, q["links"]), "hub": q["hub"], "round": q["round"], "links": q["links"],
             "start": q["start"], "open": q["open"], "ratio": round(q["ratio"], 2), "capital": round(q["capital"] / 1000, 1),
             "km": round(float(M.track[q["links"]].sum())), "riders": round(q["rail_day"] * 365 / 1e6, 1)} for n, q in enumerate(P)]
    rows, ev, given = [], {}, {}
    for y in years:
        theirs = {i for i, o in others.items() if o <= y}
        open_ = theirs | {i for q in P if q["open"] <= y for i in q["links"]}
        ev[y], given[y] = M.evaluate(open_, year=y), M.evaluate(theirs, year=y)
        spent = sum(q["capital"] * min(1, max(0, (y + 1 - q["start"]) / q["years"])) for q in P)
        rows.append({"year": y, "km": round(float(M.track[list(open_)].sum())) if open_ else 0, "stations": len(M.stations_of(open_)),
                     "riders": round(ev[y]["rail"] * 365 / 1e6, 1), "spent": round(spent / 1000, 1)})
    final = set(others) | {i for q in P for i in q["links"]}
    last = ev[LOAD_YEAR]
    n_trains, double, _ = M.trains(last["load"])
    of = {i: n + 1 for n, q in enumerate(P) for i in q["links"]}
    links = {int(i): {"p": of.get(i, 0), "open": others.get(i) or P[of[i] - 1]["open"], "load": round(float(last["load"][i])),
                      "headway": round(M.p["costs"]["service_hours"] * 60 / float(n_trains[i])), "double": bool(double[i])} for i in final}
    used, by_c, km_c = M.stations_of(final), {}, {}
    for s in used:
        c = M.st[M.sid[s]]["country"]
        by_c[c] = by_c.get(c, 0) + 1
    for i in final:
        for s in (M.la[i], M.lb[i]):
            c = M.st[M.sid[s]]["country"]
            km_c[c] = km_c.get(c, 0) + float(M.track[i]) / 2
    first = {}
    for i, l in links.items():
        for s in (M.la[i], M.lb[i]):
            first[M.sid[s]] = min(first.get(M.sid[s], 9999), l["open"])
    capital = sum(q["capital"] for q in P)
    hubs = sorted((s for s in M.sid if M.st[s]["pop"] >= pl["hub_pop"]), key=lambda s: -M.st[s]["pop"])
    summary = {"projects": len(P), "km": round(float(M.track[list(final)].sum())), "stations": len(used), "stations_by_country": by_c,
               "km_by_country": {k: round(v) for k, v in km_c.items()},
               "km_by_terrain": {k: round(sum(M.links[i]["km"][k] * M.p["costs"]["circuity"][k] for i in final)) for k in CLASSES},
               "capital": round(capital / 1000), "done": max(q["open"] for q in P),
               "riders": {y: rows[y - b["start"]]["riders"] for y in (2040, 2050, 2075, 2100)},
               "km_open": {y: rows[y - b["start"]]["km"] for y in (2040, 2050, 2075, 2100)},
               "air_trips_cut": round(last["air_trips"] * 365 / 1e6), "fares": round(last["fares"] * 365 / 1e9, 1), "opex": round(last["opex"] / 1000, 1),
               "return": round(programme(M, P, ev, given), 2),
               "under_1": round(sum(q["capital"] for q in P if q["ratio"] < 1) / capital, 2),
               "first_line": {M.st[s]["name"]: first.get(s) for s in hubs}}
    return {"projects": proj, "years": rows, "links": links, "summary": summary, "first": first}


def run():
    M = Model()
    budget, rate = plan.per_resident_budget(M)
    plans, sens = {}, {}
    for k, f in sorted(BUDGETS, key=lambda x: x[0] != "main"):
        if k == "all48":
            Mk, P = reach_all48(projects_of("big", budget * f, p=rosy())[1], budget * f)
        else:
            Mk, P = projects_of(k, budget * f, p=rosy() if k == "big" else None)
        plans[k] = describe(Mk, P)
        if k != "main":   # its own costs and border checks: what differs from the links' figures below
            for q in P:
                share = q["capital"] / float(Mk.capital[q["links"]].sum())
                for i in q["links"]:
                    plans[k]["links"][i].update(capital=round(float(Mk.capital[i]) * share / 1000, 2), min=round(float(Mk.mins[i])),
                                                border=round(float(Mk.border[i])))
        if k == "all48":
            add_stops(Mk, plans[k])
    for k, (title, p, case) in versions().items():
        got = describe(*projects_of(k, budget * MAIN, p=p, case=case))
        sens[k] = {"title": title, **got["summary"], "links": sorted(got["links"])}
    main = plans["main"]
    for i, l in main["links"].items():
        l["sure"] = 1 + sum(i in s["links"] for s in sens.values())
    sure = sum(round(float(M.track[i])) for i, l in main["links"].items() if l["sure"] == 1 + len(sens))
    main["summary"]["km_in_every_version"] = sure

    used = sorted({i for pl in plans.values() for i in pl["links"]})
    W = Model(all48=True)      # every link and station there is, M's first
    links = [{"i": i, "a": W.links[i]["a"], "b": W.links[i]["b"], "path": coords(W, i), "km": round(float(W.track[i])),
              "min": round(float(W.mins[i])), "terrain": {k: round(W.links[i]["km"][k]) for k in CLASSES if W.links[i]["km"][k] >= 1},
              "capital": round(float(W.capital[i]) / 1000, 2), "border": round(float(W.border[i]))} for i in used]
    places = {**W.st, **{x["id"]: x["station"] for x in load_all48()["stops"]}}
    served = {s for pl in plans.values() for s in pl["first"]}
    stations = [{"id": s, "name": v["name"], "country": v["country"], "state": CITY_STATE.get(s, v["state"]), "pop": v["pop"],
                 "lat": v["lat"], "lon": v["lon"], "major": v["kind"] == "major"} for s, v in places.items() if s in M.si or s in served]
    for pl in plans.values():
        pl["summary"]["states"] = len({x["state"] for x in stations if x["country"] == "US" and x["id"] in pl["first"]})
    b = M.p["budget"]
    meta = {"budget": round(budget * MAIN / 1000, 1), "rate": round(rate * MAIN), "texas_rate": round(rate), "people": b["population"],
            "budgets": {k: round(budget * f / 1000, 1) for k, f in BUDGETS}, "load_year": LOAD_YEAR, "hub_pop": M.p["plan"]["hub_pop"],
            "floor": b["floor_ratio"], "first_line_floor": b["first_line_floor"], "versions": 1 + len(sens), "fits": M.fits,
            "candidates": len(plan.candidates(M)), "links": len(M.links), "ride_cap": M.p["hsr"]["max_ride_min"],
            "sensitivity": {k: {x: y for x, y in v.items() if x != "links"} for k, v in sens.items()}}
    os.makedirs(os.path.join(ROOT, "docs", "data"), exist_ok=True)
    fares = {"fixed": M.p["hsr"]["fare_fixed"], "per_km": M.p["hsr"]["fare_per_km"], "factor": M.p["hsr"]["fare_factor"]}
    with open(os.path.join(ROOT, "docs", "data", "plan.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "plans": plans, "links": links, "stations": stations, "stop_min": M.p["hsr"]["stop_min"], "fares": fares},
                  f, separators=(",", ":"), ensure_ascii=False)
    write_results(meta, plans, M)
    print(json.dumps({k: v["summary"] for k, v in plans.items()}, indent=1, ensure_ascii=False))
    print(json.dumps(meta["sensitivity"], indent=1, ensure_ascii=False))


def coords(M, i):
    l = M.links[i]
    a, b = M.st[l["a"]], M.st[l["b"]]
    return [[a["lat"], a["lon"]]] + [list(v) for v in l["via"]] + [[b["lat"], b["lon"]]]


def write_results(meta, plans, M):
    main = plans["main"]
    s = main["summary"]
    by = lambda d: ", ".join(f"{k} {v:,}" for k, v in sorted(d.items()))  # noqa: E731
    L = ["# Results", "", "Written by `tools/build_plan.py`; the numbers the README and the map quote.", "",
         f"## The main plan: ${meta['budget']}B a year", "",
         f"- {s['projects']} projects, {s['km']:,} km of track ({by(s['km_by_country'])}), {s['stations']} stations ({by(s['stations_by_country'])})",
         f"- ${s['capital']:,}B to build (2025 dollars, high costs, no learning); the last line opens in {s['done']}",
         f"- {s['riders'][2050]:.0f}M riders a year in 2050, {s['riders'][2100]:.0f}M in 2100, with {s['air_trips_cut']}M fewer air trips",
         f"- in 2100, ${s['fares']}B a year in fares against ${s['opex']}B in running costs",
         f"- **each dollar spent returns ${s['return']:.2f}** over the whole programme; {s['under_1']:.0%} of the money goes to lines returning less than a dollar",
         f"- {s['km_in_every_version']:,} km of it is built in all {meta['versions']} versions of the model below", "",
         "## The three plans", "", f"The main plan spends ${meta['rate']} a year for each of the three countries' {sum(meta['people'].values()) / 1e6:.0f}M people, half of what "
         f"Texas Transit's plan spends on high-speed rail (${meta['texas_rate']} a Texan). Go Big and All 48 spend Texas's rate, with everything within reason going rail's way. Each rate is reached over "
         f"{M.p['budget']['ramp_years']} years.", "",
         "| Plan | $B a year | Projects | States | km | $B | Last opens | km open 2040 | 2050 | 2075 | Riders 2100 (M) | Return per $1 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, _ in BUDGETS:
        x = plans[k]["summary"]
        L.append(f"| {TITLE[k]} | {meta['budgets'][k]} | {x['projects']} | {x['states']} | {x['km']:,} | {x['capital']:,} | {x['done']} | {x['km_open'][2040]:,} | "
                 f"{x['km_open'][2050]:,} | {x['km_open'][2075]:,} | {x['riders'][2100]:.0f} | {x['return']:.2f} |")
    L += ["", "## How sure is it? The main plan under other assumptions", "",
          "| Version | Projects | km | $B | Riders 2100 (M) | Return per $1 |", "|---|---|---|---|---|---|",
          f"| Main plan | {s['projects']} | {s['km']:,} | {s['capital']:,} | {s['riders'][2100]:.0f} | {s['return']:.2f} |"]
    for x in meta["sensitivity"].values():
        L.append(f"| {x['title']} | {x['projects']} | {x['km']:,} | {x['capital']:,} | {x['riders'][2100]:.0f} | {x['return']:.2f} |")
    cols = [(TITLE[k], plans[k]["summary"]) for k, _ in BUDGETS] + [(k, v) for k, v in meta["sensitivity"].items()]
    L += ["", "## When each big city's first line opens", "", "| City | " + " | ".join(k for k, _ in cols) + " |", "|---|" + "---|" * len(cols)]
    for c in s["first_line"]:
        L.append(f"| {c} | " + " | ".join(str(x["first_line"].get(c) or "never") for _, x in cols) + " |")
    L += ["", "## What All 48 adds to Go Big", "", "| Line | Starts | Opens | km | $B | Return per $1 | Riders added (M a year) |",
          "|---|---|---|---|---|---|---|"]
    for p in plans["all48"]["projects"]:
        if p["hub"] == "all 48":
            L.append(f"| {p['name']} | {p['start']} | {p['open']} | {p['km']} | {p['capital']} | {p['ratio']} | {p['riders']} |")
    L += ["", "And stops on lines that already pass: Wilmington, Delaware and Weirton, West Virginia."]
    L += ["", "## Projects in the main plan, in the order they start", "", "Versions: how many of the model's versions also build all of it.", "",
          "| # | Project | Turn | Starts | Opens | km | $B | Return per $1 | Riders added (M a year) | Versions |", "|---|---|---|---|---|---|---|---|---|---|"]
    for p in main["projects"]:
        turn = f"{p['hub']} {p['round']}" if p["hub"] else "best left anywhere"
        L.append(f"| {p['n']} | {p['name']} | {turn} | {p['start']} | {p['open']} | {p['km']} | {p['capital']} | {p['ratio']} | {p['riders']} | "
                 f"{min(main['links'][i]['sure'] for i in p['links'])} of {meta['versions']} |")
    L += ["", f"## Busiest links in {LOAD_YEAR}", "", "| Link | Riders a day | Trains |", "|---|---|---|"]
    for i in sorted(main["links"], key=lambda i: -main["links"][i]["load"])[:15]:
        l, x = M.links[i], main["links"][i]
        L.append(f"| {M.st[l['a']]['name']} - {M.st[l['b']]['name']} | {x['load']:,} | every {x['headway']} min{', double-length' if x['double'] else ''} |")
    with open(os.path.join(ROOT, "study", "results.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


def simulate_only(key):
    budget, _ = plan.per_resident_budget(Model())
    _, p, case = versions().get(key, (None, rosy() if key == "big" else None, None))
    projects_of(key, budget * dict(BUDGETS).get(key, MAIN), p=p, case=case)


if __name__ == "__main__":
    keys = [a for a in sys.argv[1:] if not a.startswith("-")]
    if keys:
        for k in keys:
            simulate_only(k)
    else:
        run()
