"""The plan: which lines to build, in what order, and when the money allows.

Candidates. Every single link (data/network/links.json), except a link between two cities of under a
million people in different states, provinces or countries: a smaller city joins the network through its
own state's (Roanoke through Richmond, not Greensboro). And, for every pair of cities of a million or more
up to PATH_KM apart, the fastest path between them over the candidate links, as one project (a big-city
corridor crosses state lines wherever it runs).

Value. A candidate is valued on top of everything already started, at the travel of its own working life
(appraisal year: opening + growth.appraise_after_opening), as (gain + wider + any operating surplus) x 50
years at 3% over capital plus any operating deficit x the same.

Order: radiating out from the biggest places. The hubs (cities of hub_pop or more) take turns, biggest
first: at its turn a hub builds its best-valued candidate that leaves from its own network (the hub, or any
station already joined to it within hub_reach_km of it), if that clears the floor ratio; a hub
with nothing above the floor passes. After every rest_every hub turns, the rest of the continent has a turn:
the best candidate with no station within any hub's reach (Alberta, the Gulf Coast, the Mountain West,
southern Mexico ...). When every hub passes, the best candidate anywhere above the floor is built. So every big city starts its first line early, and each grows outward from there.

Money. Year by year from budget.start: a project spends its capital evenly over its build years and starts
in the first year the budget has room for it all; while the project whose turn it is waits for money,
nothing jumps ahead of it. A project must open by budget.end.
"""
from multiprocessing import Pool

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from na.model import Model

PATH_KM = 900

_M = None
_C = None


def candidates(M):
    """[{"links": frozenset, "stations": frozenset}] for the singles (under the state rule) and big-city paths."""
    out = set()
    for i, l in enumerate(M.links):
        a, b = M.st[l["a"]], M.st[l["b"]]
        if a["kind"] != "major" and b["kind"] != "major" and (a["country"], a["state"]) != (b["country"], b["state"]):
            continue
        out.add(frozenset([i]))
    n = M.n_st
    w = M.mins + M.p["hsr"]["stop_min"]
    g = csr_matrix((np.concatenate([w, w]), (np.concatenate([M.la, M.lb]), np.concatenate([M.lb, M.la]))), shape=(n, n))
    major = [i for i, s in enumerate(M.sid) if M.st[s]["kind"] == "major"]
    _, pred = dijkstra(g, directed=False, indices=major, return_predecessors=True)
    lk = {}
    for i in range(len(M.links)):
        lk[(M.la[i], M.lb[i])] = lk[(M.lb[i], M.la[i])] = i
    for r, a in enumerate(major):
        for b in major:
            if b <= a or M.st_km[a, b] > PATH_KM or pred[r, b] < 0:
                continue
            path, c = [], b
            while c != a:
                q = pred[r, c]
                path.append(lk[(q, c)])
                c = q
            out.add(frozenset(path))
    cands = sorted(out, key=lambda c: (len(c), sorted(c)))
    return [{"links": c, "stations": frozenset(int(s) for i in c for s in (M.la[i], M.lb[i]))} for c in cands]


def build_years(M, links):
    b = M.p["budget"]["build_years"]
    return int(min(b["max"], round(b["base"] + b["per_100km"] * float(M.track[list(links)].sum()) / 100)))


def value(M, built, new, year, cache):
    """(ratio, capital $M, gain+wider $M a year, fares - opex $M a year, more rail trips a day) of adding
    `new` to `built`, at `year`'s travel. cache: {year: evaluation of built}."""
    pv = M.p["benefits"]["pv_factor"]
    if year not in cache:
        cache[year] = M.evaluate(built, year=year)
    cur = cache[year]
    km_before = float(M.track[list(built)].sum()) if built else 0.0
    cap = M.capital_of(new, built, km_before)
    ev = M.evaluate(built | new, year=year)
    gain = (ev["gain"] + ev["wider"] - cur["gain"] - cur["wider"]) * 365 / 1e6
    margin = (ev["fares"] - cur["fares"]) * 365 / 1e6 - M.opex_year(new)
    ratio = (gain + max(margin, 0.0)) * pv / (cap + max(-margin, 0.0) * pv)
    return ratio, cap, gain, margin, ev["rail"] - cur["rail"]


def appraisal_year(M, t, by):
    g = M.p["growth"]
    return min(t + by + g["appraise_after_opening"], g["end"])


def _init(case, p):
    global _M, _C
    _M = Model(p=p, case=case)
    _C = candidates(_M)


def _score(args):
    built, t, idx = args
    cache, out = {}, []
    for k in idx:
        new = set(_C[k]["links"]) - built
        if not new:
            continue
        by = build_years(_M, new)
        r, cap, g, m, rail = value(_M, built, new, appraisal_year(_M, t, by), cache)
        out.append((k, r, cap, g, m, rail, by))
    return out


def components(M, built):
    """Station -> component id over the built links."""
    parent = list(range(M.n_st))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i in built:
        a, b = find(M.la[i]), find(M.lb[i])
        if a != b:
            parent[a] = b
    return [find(x) for x in range(M.n_st)]


def simulate(per_year, case=None, p=None, workers=4, log=print):
    """Build year by year under `per_year` ($M a year). Returns (Model, [project dicts])."""
    M = Model(p=p, case=case)
    C = candidates(M)
    b, pl = M.p["budget"], M.p["plan"]
    floor = b["floor_ratio"]
    start, end = b["start"], b["end"]
    hubs = sorted((i for i, s in enumerate(M.sid) if M.st[s]["pop"] >= pl["hub_pop"]), key=lambda i: -M.st[M.sid[i]]["pop"])
    near = {h: {s for s in range(M.n_st) if M.st_km[h, s] <= pl["hub_reach_km"]} for h in hubs}
    log(f"{len(C)} candidates; {len(hubs)} hubs: " + ", ".join(M.st[M.sid[h]]["name"] for h in hubs))
    spent = {y: 0.0 for y in range(start, end + 1)}
    built, projects, ptr = set(), [], 0
    rounds = {h: 0 for h in hubs}
    reach = set().union(*near.values())
    rest_turn, since_rest = 0, 0       # the rest of the continent's turn comes after every rest_every hub turns
    chunks = [list(range(k, len(C), workers * 4)) for k in range(workers * 4)]
    with Pool(workers, initializer=_init, initargs=(case, M.p)) as pool:
        for t in range(start, end + 1):
            while True:
                res = [x for part in pool.map(_score, [(built, t, ch) for ch in chunks]) for x in part]
                if not res:
                    break
                comp = components(M, built)
                pick = None
                if since_rest >= pl["rest_every"]:
                    far = [x for x in res if not C[x[0]]["stations"] & reach]
                    best = max(far, key=lambda x: x[1]) if far else None
                    if best and best[1] >= floor:
                        pick = ("rest", ptr, best)
                    else:
                        since_rest = 0
                for j in range(len(hubs) if pick is None else 0):
                    h = hubs[(ptr + j) % len(hubs)]
                    # where its lines can leave from: its own network's stations within reach of it
                    mine = ({s for s in range(M.n_st) if comp[s] == comp[h]} | {h}) & near[h]
                    ok = [x for x in res if C[x[0]]["stations"] & mine]
                    if ok:
                        best = max(ok, key=lambda x: x[1])
                        if best[1] >= floor:
                            pick = (h, (ptr + j) % len(hubs), best)
                            break
                if pick is None:
                    best = max(res, key=lambda x: x[1])
                    if best[1] >= floor:
                        pick = (None, ptr, best)
                if pick is None:
                    break
                h, hi, (k, r, cap, g, m, rail, by) = pick
                rest = h == "rest"
                if rest:
                    h = None
                per = cap / by
                if t + by > end or any(spent[y] + per > per_year + 1e-6 for y in range(t, t + by)):
                    ptr = hi            # its turn holds until the money is there
                    break
                for y in range(t, t + by):
                    spent[y] += per
                new = set(C[k]["links"]) - built
                built |= new
                if rest:
                    rest_turn += 1
                    since_rest = 0
                elif h is not None:
                    rounds[h] += 1
                    since_rest += 1
                ptr = (hi + 1) % len(hubs) if h is not None else ptr
                projects.append({"links": sorted(int(i) for i in new), "ratio": r, "capital": cap, "gain": g, "margin": m,
                                 "rail_day": rail, "start": t, "open": t + by, "years": by,
                                 "appraise": appraisal_year(M, t, by),
                                 "hub": M.st[M.sid[h]]["name"] if h is not None else ("rest of the continent" if rest else None),
                                 "round": rounds[h] if h is not None else (rest_turn if rest else None)})
                log(f"  {len(projects):3d}. {t}-{t + by} {name(M, new)}"
                    f"{' (' + M.st[M.sid[h]]['name'] + ' ' + str(rounds[h]) + ')' if h is not None else (' (rest)' if rest else '')}: "
                    f"ratio {r:.2f}, ${cap / 1000:.1f}B")
    return M, projects


def name(M, links):
    """'Boston - Washington' for a set of links: the chain's two ends (or its biggest stations)."""
    deg = {}
    for i in links:
        for s in (M.la[i], M.lb[i]):
            deg[s] = deg.get(s, 0) + 1
    ends = [s for s, d in deg.items() if d == 1] or list(deg)
    ends = sorted(ends, key=lambda s: -M.st[M.sid[s]]["pop"])[:2]
    ends = sorted(ends, key=lambda s: (M.st[M.sid[s]]["lon"]))
    return " - ".join(M.st[M.sid[s]]["name"] for s in ends)


def per_resident_budget(M):
    """$M a year: Texas Transit's high-speed spend per Texan a year (its best-ratio plan: $429.3B of high-speed
    capital, 2025-2100, for 29.1M Texans), times the three countries' people."""
    b = M.p["budget"]
    rate = b["per_resident_year"] or 429_300 / 76 / 29.145505   # $ per person a year
    people = b["population"]
    return rate * sum(people.values()) / 1e6, rate
