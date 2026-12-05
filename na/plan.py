"""The plan: which links to build, in what order, and when the money allows.

Candidates are every single link (data/network/links.json) and, for every pair of major stations
(a million people or more) up to PATH_KM apart, the fastest path between them over the candidate links,
as one project. Greedy, best ratio first: each round values every candidate on top of what's already
chosen (its new links and stations only), takes the best, and stops when the best is under the floor.
The queue is then timed under a yearly budget (schedule): each project starts as early as the money
allows, never before the one ahead of it, and takes build_years.
"""
import math
from multiprocessing import Pool

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from na.model import Model

PATH_KM = 900

_M = None


def _init(case, p):
    global _M
    _M = Model(p=p, case=case)


def candidates(M):
    out = {frozenset([i]) for i in range(len(M.links))}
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
    return sorted(out, key=lambda c: (len(c), sorted(c)))


def value(M, cur, built, new):
    """(ratio, capital $M, gain+wider $M a year, fares - opex $M a year, evaluation) of adding `new`."""
    p = M.p
    pv = p["benefits"]["pv_factor"]
    km_before = float(M.track[list(built)].sum()) if built else 0.0
    cap = M.capital_of(new, built, km_before)
    ev = M.evaluate(built | new)
    gain = (ev["gain"] + ev["wider"] - cur["gain"] - cur["wider"]) * 365 / 1e6
    margin = (ev["fares"] - cur["fares"]) * 365 / 1e6 - M.opex_year(new)
    ratio = (gain + max(margin, 0.0)) * pv / (cap + max(-margin, 0.0) * pv)
    return ratio, cap, gain, margin, ev


def _score(args):
    built, cur, cands = args
    out = []
    for c in cands:
        new = set(c) - built
        if new:
            r, cap, g, m, _ = value(_M, cur, built, new)
            out.append((r, cap, g, m, c))
    return out


def greedy(case=None, p=None, floor=None, workers=4, log=print):
    """The queue: [{links, ratio, capital, gain, margin, ...}] best ratio first, each valued on top of
    those before it."""
    M = Model(p=p, case=case)
    floor = M.p["budget"]["floor_ratio"] if floor is None else floor
    cands = candidates(M)
    log(f"{len(cands)} candidates ({len(M.links)} links, {len(cands) - len(M.links)} major-city paths)")
    built, cur = set(), M.evaluate(set())
    queue = []
    chunks = [cands[i::workers * 4] for i in range(workers * 4)]
    with Pool(workers, initializer=_init, initargs=(case, M.p)) as pool:
        while True:
            res = [x for part in pool.map(_score, [(built, cur, ch) for ch in chunks]) for x in part]
            if not res:
                break
            r, cap, g, m, c = max(res, key=lambda x: x[0])
            if r < floor:
                break
            new = set(c) - built
            _, _, _, _, ev = value(M, cur, built, new)
            built |= new
            queue.append({"links": sorted(int(i) for i in new), "ratio": r, "capital": cap, "gain": g, "margin": m,
                          "rail_day": ev["rail"] - cur["rail"]})
            cur = ev
            log(f"  {len(queue):3d}. {name(M, new)}: ratio {r:.2f}, ${cap / 1000:.1f}B, "
                f"{(queue[-1]['rail_day']) * 365 / 1e6:.1f}M more riders a year")
    return M, queue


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


def build_years(M, links):
    b = M.p["budget"]["build_years"]
    return int(min(b["max"], round(b["base"] + b["per_100km"] * float(M.track[list(links)].sum()) / 100)))


def schedule(M, queue, per_year_musd, start=None, end=None):
    """Opening years for the queue under a yearly budget: each project spends its capital evenly over its
    build years, starting as early as the year's unspent money allows and never before the project ahead
    of it. Returns ([{start, open} or None per project], spend by year)."""
    b = M.p["budget"]
    start, end = start or b["start"], end or b["end"]
    years = list(range(start, end + 1))
    spent = {y: 0.0 for y in years}
    out, earliest = [], start
    for q in queue:
        by = build_years(M, q["links"])
        per = q["capital"] / by
        s = earliest
        while s + by - 1 <= end and any(spent[y] + per > per_year_musd + 1e-6 for y in range(s, s + by)):
            s += 1
        if s + by - 1 > end or per > per_year_musd:
            out.append(None)
            earliest = end + 1
            continue
        for y in range(s, s + by):
            spent[y] += per
        out.append({"start": s, "open": s + by})
        earliest = s
    return out, spent


def per_resident_budget(M):
    """$M a year: Texas Transit's high-speed spend per Texan a year (its best-ratio plan: $429.3B of high-speed
    capital, 2025-2100, for 29.1M Texans), times the three countries' people."""
    b = M.p["budget"]
    rate = b["per_resident_year"] or 429_300 / 76 / 29.145505   # $ per person a year
    people = b["population"]
    return rate * sum(people.values()) / 1e6, rate
