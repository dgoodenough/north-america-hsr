"""How the plans compare with the high-speed lines the rest of the world has built.

    python tools/compare_world.py cities   # where the cities are, and the UN's counts -> data/world/*.csv (needs data/raw/wup, xlrd)
    python tools/compare_world.py          # -> docs/data/world.json and study/world.md (seconds)

Lines: data/world/lines.csv, every line open today that was built new for 250 km/h or more, like the ones these plans
propose. Rows with no line name are ordinary track that high-speed trains run on over, so their riders count on the
lines, but the track isn't compared.

One yardstick for everyone: how many people a line joins, and how far apart. Every pair of cities on a network within
MAX_HOURS of each other counts (people x people)^POWER / km^DISTANCE, the shape of the plans' own demand model, on each
line its fastest route uses; a pair in two countries counts CROSS_BORDER as much. A line scores the average over its length, with
Paris-Lyon 100. Terrain, cost, fares and how much people like trains are left out on purpose.

People: everyone who lives within REACH_KM of a station, each counted at the nearest one, from a map of where people live
(tools/build_people.py). The map lacks three countries. Canadian stations count their census metro area. Chinese and
Moroccan ones count the UN's cities within reach, by the 2018 edition's urban areas or the 2025 edition's dense cities, whichever
is more: the first misses small cities, the second suburbs. Monterrey counts its metro area too: the map puts 8.9
million people near a city of 5.3 million.
"""
import csv
import gzip
import heapq
import json
import math
import os
import re
import sys
import unicodedata
from collections import defaultdict

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from na.geo import km  # noqa: E402

RAW, WORLD = os.path.join(ROOT, "data", "raw", "wup"), os.path.join(ROOT, "data", "world")
REACH_KM, MAX_HOURS, POWER, DISTANCE, CROSS_BORDER, SHORTEST = 40, 5, 0.93, 1.92, 0.25, 80
FAST, ORDINARY = 210, 120          # km/h, stops included
WEAK = 0.05                        # a network's weakest twentieth doesn't set its bar
MONTERREY = "MX_Monterrey"
PLACES = ["Europe", "China", "Japan", "South Korea", "Taiwan", "Morocco", "Saudi Arabia", "Indonesia"]
SETS = ["Europe", "China", "Japan"]    # enough lines to have a bar
PLANS = {"main": "Main Plan", "big": "Go Big", "aboard": "All Aboard"}
EUROPE = ["Spain", "France", "Germany", "Italy", "Belgium", "Netherlands", "Great Britain", "Austria", "Turkey"]
ISO = {"China": ("CN", 156), "Japan": ("JP", 392), "South Korea": ("KR", 410), "Taiwan": ("TW", 158), "Spain": ("ES", 724), "France": ("FR", 250),
       "Germany": ("DE", 276), "Italy": ("IT", 380), "Belgium": ("BE", 56), "Netherlands": ("NL", 528), "Great Britain": ("GB", 826),
       "Austria": ("AT", 40), "Turkey": ("TR", 792), "Morocco": ("MA", 504), "Saudi Arabia": ("SA", 682), "Indonesia": ("ID", 360),
       "Switzerland": ("CH", 756), "US": ("US", 840), "CA": ("CA", 124), "MX": ("MX", 484)}
# named as the UN doesn't, or shared with a bigger city elsewhere in the country
AT = {"Taizhou Zhejiang": ("CN", 28.66, 121.42), "Hunchun": ("CN", 42.86, 130.37), "Ulanqab": ("CN", 41.03, 113.12), "Kyoto": ("JP", 35.01, 135.77), "Iksan": ("KR", 35.95, 126.95),
      "Zamora": ("ES", 41.50, -5.74), "Mokpo": ("KR", 34.79, 126.38), "Angouleme": ("FR", 45.65, 0.16), "Freiburg": ("DE", 47.99, 7.85),
      "Toledo": ("ES", 39.867, -4.017)}


def plain(s):
    return re.sub(r"[^a-z ]", "", unicodedata.normalize("NFKD", s.replace("ı", "i")).encode("ascii", "ignore").decode().lower()).strip()


def world_lines():
    with open(os.path.join(WORLD, "lines.csv"), encoding="utf-8") as f:
        return [{**r, "chains": [c.split(";") for c in r["cities"].split("|")]} for r in csv.DictReader(f)]


def plan_data():
    with open(os.path.join(ROOT, "docs", "data", "plan.json"), encoding="utf-8") as f:
        return json.load(f)


def cities():
    """Say where each city in lines.csv is, and keep the UN's cities near the Chinese and Moroccan ones."""
    import xlrd
    un = []
    with gzip.open(os.path.join(RAW, "WUP2025-DB-DEGURBA-Cities-Population-Surface-Data.csv.gz"), "rt", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["Year"] == "2025":
                un.append((2025, r["ISO2_Code"], r["City_Name"], float(r["PWCent_Latitude"]), float(r["PWCent_Longitude"]), float(r["Pop_1Jan"]) * 1000))
    sh = xlrd.open_workbook(os.path.join(RAW, "WUP2018-F12-Cities_Over_300K.xls")).sheet_by_index(0)
    h = next(i for i in range(40) if "Urban Agglomeration" in sh.row_values(i))
    col = {str(x): i for i, x in enumerate(sh.row_values(h))}
    two = {n: c for c, n in ISO.values()}
    for i in range(h + 1, sh.nrows):
        r = sh.row_values(i)
        un.append((2018, two.get(int(r[col["Country Code"]]), "-"), r[col["Urban Agglomeration"]], float(r[col["Latitude"]]), float(r[col["Longitude"]]),
                   float(r[col["2025.0"]]) * 1000))
    by = defaultdict(list)
    for u in un:
        for part in {plain(p) for p in re.split(r"[(),/]| - ", u[2])}:
            by[part].append(u)
    where = {}
    for r in world_lines():
        for c in {c for ch in r["chains"] for c in ch} - set(where):
            if c in AT:
                where[c] = AT[c]
                continue
            home = ISO[r["region"]][0] if r["region"] else None
            near = [ISO[x][0] for x in EUROPE + ["Switzerland"]] + ["MA", "KR", "CN"]
            found = [u for u in by[plain(c)] if u[1] == home] or [u for u in by[plain(c)] if u[1] in near]
            if not found:
                raise SystemExit(f"no city {c} in {r['region'] or 'the region'}: {by[plain(c)][:3]}")
            u = max(found, key=lambda u: u[5])
            where[c] = (u[1], round(u[3], 3), round(u[4], 3))
    spots = np.radians([w[1:] for w in where.values() if w[0] in ("CN", "MA")])
    keep = []
    for u in (u for u in un if u[1] in ("CN", "MA", "-")):
        a, o = math.radians(u[3]), math.radians(u[4])
        d = 2 * np.arcsin(np.sqrt(np.sin((spots[:, 0] - a) / 2) ** 2 + np.cos(a) * np.cos(spots[:, 0]) * np.sin((spots[:, 1] - o) / 2) ** 2)) * 6371
        if d.min() <= REACH_KM:
            keep.append(u)
    for name, head, rows in (("un_cities.csv", ["edition", "country", "city", "lat", "lon", "people"],
                              [(u[0], u[1], u[2], round(u[3], 3), round(u[4], 3), round(u[5])) for u in keep]),
                             ("cities.csv", ["city", "country", "lat", "lon"], [(c, *w) for c, w in where.items()])):
        with open(os.path.join(WORLD, name), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(head)
            w.writerows(rows)
    print(len(keep), "UN cities near", len(where), "places")


def load():
    """The two counts of people: squares of the settlement map, and the UN's Chinese and Moroccan cities."""
    with gzip.open(os.path.join(WORLD, "people.csv.gz"), "rt", encoding="utf-8") as f:
        squares = np.loadtxt(f, delimiter=",", skiprows=1)
    with open(os.path.join(WORLD, "un_cities.csv"), encoding="utf-8") as f:
        un = {e: np.array([(r["lat"], r["lon"], r["people"]) for r in rows if r["edition"] == e], float) for rows in [list(csv.DictReader(f))] for e in ("2018", "2025")}
    return {"map": squares, **un}


def nearest(points, spots, reach):
    """People at `points` (lat, lon, people) within reach, each at the nearest of `spots`."""
    a, o = np.radians(points[:, 0]), np.radians(points[:, 1])
    best, at = np.full(len(points), float(reach)), np.full(len(points), -1)
    for k, (x, y) in enumerate(np.radians(spots)):
        near = np.flatnonzero(np.abs(a - x) * 6371 <= reach)
        d = 2 * 6371 * np.arcsin(np.sqrt(np.sin((a[near] - x) / 2) ** 2 + math.cos(x) * np.cos(a[near]) * np.sin((o[near] - y) / 2) ** 2))
        hit = near[d <= best[near]]
        best[hit], at[hit] = d[d <= best[near]], k
    return np.bincount(at[at >= 0], points[at >= 0, 2], len(spots))


def people(spots, counts, reach=REACH_KM):
    """{station: people}, given {station: (lat, lon, country, its own metro area or 0)}."""
    where = [v[:2] for v in spots.values()]
    total = nearest(counts["map"], where, reach)
    un = np.maximum(nearest(counts["2018"], where, REACH_KM), nearest(counts["2025"], where, REACH_KM))
    out = {}
    for i, (s, v) in enumerate(spots.items()):
        out[s] = v[3] if s == MONTERREY else total[i] + (v[3] if v[2] == "CA" else un[i])
    return out


def busy(edges, pop, country, border=CROSS_BORDER, distance=DISTANCE):
    """The yardstick on each edge (a, b, km, hours)."""
    g = defaultdict(list)
    for k, (a, b, x, h) in enumerate(edges):
        g[a].append((b, x, h, k))
        g[b].append((a, x, h, k))
    out = np.zeros(len(edges))
    for s in g:
        t, far, came, q, done = {s: 0.0}, {s: 0.0}, {}, [(0.0, s)], set()
        while q:
            _, u = heapq.heappop(q)
            if u in done:
                continue
            done.add(u)
            for v, x, h, k in g[u]:
                if t[u] + h < t.get(v, 1e9) and t[u] + h <= MAX_HOURS:
                    t[v], far[v], came[v] = t[u] + h, far[u] + x, (u, k)
                    heapq.heappush(q, (t[v], v))
        for v in done:
            if v > s:
                w = (pop[s] * pop[v] / 1e12) ** POWER / max(far[v], SHORTEST) ** distance * (1 if country[s] == country[v] else border)
                while v != s:
                    v, k = came[v]
                    out[k] += w
    return out


def world(counts, reach=REACH_KM, **kw):
    """[(region, line, km, speed, opened, yardstick)]"""
    with open(os.path.join(WORLD, "cities.csv"), encoding="utf-8") as f:
        at = {r["city"]: (float(r["lat"]), float(r["lon"]), r["country"], 0) for r in csv.DictReader(f)}
    pop = people(at, counts, reach)
    edges, owner = [], []
    for r in world_lines():
        hops = [(a, b, km(at[a][:2], at[b][:2])) for ch in r["chains"] for a, b in zip(ch, ch[1:])]
        scale = float(r["km"]) / sum(h[2] for h in hops) if r["line"] else 1.2
        for a, b, d in hops:
            # a new line may start or end short of the city, with ordinary track for the rest
            x = d * max(scale, 1.05)
            fast = min(x, d * scale)
            edges.append((a, b, x, fast / FAST + (x - fast) / ORDINARY if r["line"] else x / ORDINARY))
            owner.append(r)
    y = busy(edges, pop, {c: v[2] for c, v in at.items()}, **kw)
    got = defaultdict(list)
    for e, r, v in zip(edges, owner, y):
        if r["line"]:
            got[(r["region"], r["line"])].append((e[2], v))
    return [(r["region"], r["line"], float(r["km"]), int(r["speed"]), int(r["opened"]),
             sum(x * v for x, v in got[(r["region"], r["line"])]) / sum(x for x, _ in got[(r["region"], r["line"])])) for r in world_lines() if r["line"]]


def plans(counts, D, reach=REACH_KM, **kw):
    """{plan: [(line, km, opened, yardstick)]}"""
    st, links = {s["id"]: s for s in D["stations"]}, {x["i"]: x for x in D["links"]}
    out = {}
    for key in PLANS:
        ids = sorted(int(i) for i in D["plans"][key]["links"])
        on = {links[i][e] for i in ids for e in "ab"}
        pop = people({s: (st[s]["lat"], st[s]["lon"], st[s]["country"], st[s]["pop"]) for s in on}, counts, reach)
        y = dict(zip(ids, busy([(links[i]["a"], links[i]["b"], links[i]["km"], links[i]["km"] / FAST) for i in ids], pop, {s: st[s]["country"] for s in on}, **kw)))

        def mean(which):
            return sum(links[i]["km"] * y[i] for i in which) / sum(links[i]["km"] for i in which)
        out[key] = [(q["name"], q["km"], q["open"], mean(q["links"])) for q in D["plans"][key]["projects"]]
    return out


def level(rows, share):
    """The score that all but `share` of the kilometres reach."""
    rows = sorted(rows, key=lambda r: r["score"])
    c = np.cumsum([r["km"] for r in rows])
    return rows[int(np.searchsorted(c, c[-1] * share))]["score"]


def network(name, rows):
    rows = [dict(zip(("name", "km", "opened", "score"), r)) for r in rows]
    return {"name": name, "km": round(sum(r["km"] for r in rows)), "middle": level(rows, 0.5), "bar": level(rows, WEAK),
            "lines": sorted(rows, key=lambda r: -r["score"])}


def compare(**kw):
    counts, D = load(), plan_data()
    W = world(counts, **kw)
    unit = next(r[5] for r in W if r[1] == "Paris-Lyon") / 100
    ours = plans(counts, D, **kw)
    out = {"ours": {k: network(PLANS[k], [(n, x, o, s / unit) for n, x, o, s in v]) for k, v in ours.items()}, "theirs": {}}
    for place in PLACES:
        rows = [(r[1], r[2], r[4], r[5] / unit) for r in W if r[0] == place or place == "Europe" and r[0] in EUROPE]
        out["theirs"][place] = network(place, rows)
    for k, n in out["ours"].items():
        n["km"] = D["plans"][k]["summary"]["km"]       # with track the plan takes as built
    return out


def left_out(R):
    """Go Big's lines that share no track with the Main Plan and that, added to it one at a time, would score above Europe's
    middle, with what each would return on top of it in the plan's own model (the bar is $0.50)."""
    from na import plan
    from na.model import Model
    counts, D = load(), plan_data()
    st, links = {s["id"]: s for s in D["stations"]}, {x["i"]: x for x in D["links"]}
    unit = next(r[5] for r in world(counts) if r[1] == "Paris-Lyon") / 100
    main = {int(i) for i in D["plans"]["main"]["links"]}
    M = Model()
    given, out = frozenset(plan.committed_links(M)), []
    for q in D["plans"]["big"]["projects"]:
        if main & set(q["links"]):
            continue
        ids = sorted(main | set(q["links"]))
        on = {links[i][e] for i in ids for e in "ab"}
        pop = people({s: (st[s]["lat"], st[s]["lon"], st[s]["country"], st[s]["pop"]) for s in on}, counts)
        y = dict(zip(ids, busy([(links[i]["a"], links[i]["b"], links[i]["km"], links[i]["km"] / FAST) for i in ids], pop, {s: st[s]["country"] for s in on})))
        score = sum(links[i]["km"] * y[i] for i in q["links"]) / sum(links[i]["km"] for i in q["links"]) / unit
        if score > R["theirs"]["Europe"]["middle"]:
            out.append({"name": q["name"], "km": q["km"], "score": score, "return": round(plan.value(M, main | given, set(q["links"]), 2075, {}, given)[0], 2)})
    return sorted(out, key=lambda r: -r["score"])


def weaker(net, than):
    return [r for r in net["lines"] if r["score"] < than["bar"]]


def share_above(net, score):
    return sum(r["km"] for r in net["lines"] if r["score"] > score) / sum(r["km"] for r in net["lines"])


def tidy(x):
    if isinstance(x, dict):
        return {k: tidy(v) for k, v in x.items()}
    if isinstance(x, list):
        return [tidy(v) for v in x]
    return x if isinstance(x, (str, int)) else round(float(x), 1)


def published():
    R = compare()
    out = left_out(R)
    return {**tidy(R), "left_out": [{**tidy(r), "return": r["return"]} for r in out]}, R


def main():
    P, R = published()
    with open(os.path.join(ROOT, "docs", "data", "world.json"), "w", encoding="utf-8") as f:
        json.dump(P, f, ensure_ascii=False, separators=(",", ":"))
    md = ["# The plans beside the world's high-speed lines", "", "Written by `tools/compare_world.py`, which says how the score works: people joined and how far apart, Paris-Lyon = 100.", "",
          "| Network | km | Lines | Middle score | All but the weakest 5% of km score | Weakest line |", "|---|---|---|---|---|---|"]
    for n in [*R["ours"].values(), *R["theirs"].values()]:
        w = n["lines"][-1]
        md.append(f"| {n['name']} | {n['km']:,} | {len(n['lines'])} | {n['middle']:,.0f} | {n['bar']:,.0f} | {w['name']} ({w['score']:.0f}) |")
    say = lambda rows: "; ".join(f"{r['name']} ({r['score']:.0f})" for r in rows) or "none"  # noqa: E731
    for place in SETS:
        them = R["theirs"][place]
        md += ["", f"## {place}", ""]
        for n in R["ours"].values():
            md += [f"- **{n['name']}:** {100 * share_above(n, them['middle']):.0f}% of its km score above {place}'s middle.",
                   f"  - We'd build, weaker than nearly anything there: {say(weaker(n, them))}.",
                   f"  - They built, weaker than nearly anything in the plan: {say(weaker(them, n))}."]
    md += ["", "## Lines that, added to the Main Plan, would score above Europe's middle", "",
           "Each is added by itself. The plan leaves them out because they'd return less than $0.50 for each dollar.", "",
           "| Line | km | Score | Return per $1 |", "|---|---|---|---|", *(f"| {r['name']} | {r['km']} | {r['score']:.0f} | ${r['return']:.2f} |" for r in P["left_out"]), "",
           "## The same with other settings", "", "Share of each plan's km that score above the middle of Europe's:", "",
           "| Version | Main Plan | Go Big | All Aboard |", "|---|---|---|---|"]
    for name, kw in (("As above", {}), ("Trips across a border count fully", {"border": 1.0}), ("Trips across a border count a tenth", {"border": 0.1}),
                     ("Distance matters less (1.5)", {"distance": 1.5}), ("Distance matters more (2.3)", {"distance": 2.3}),
                     ("Only people within 25 km of a station", {"reach": 25}), ("Only people within 15 km", {"reach": 15})):
        r = compare(**kw) if kw else R
        md.append(f"| {name} | " + " | ".join(f"{100 * share_above(n, r['theirs']['Europe']['middle']):.0f}%" for n in r["ours"].values()) + " |")
    md += ["", "## Every line built elsewhere", "", "| Where | Line | km | Opened | Score |", "|---|---|---|---|---|"]
    md += [f"| {n['name']} | {x['name']} | {x['km']:.0f} | {x['opened']} | {x['score']:,.0f} |" for n in R["theirs"].values() for x in n["lines"]]
    with open(os.path.join(ROOT, "study", "world.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md[:60]))


if __name__ == "__main__":
    cities() if "cities" in sys.argv else main()
