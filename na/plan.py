"""The plan: which lines to build, in what order, and when the money allows.

Candidates. Every single link (data/network/links.json), except a link between two cities of under a
million people in different states, provinces or countries: a smaller city joins the network through its
own state's (Roanoke through Richmond, not Greensboro). And, for every pair of cities of a million or more
up to PATH_KM apart, the fastest path between them over the candidate links, as one project (a big-city
corridor crosses state lines wherever it runs).

Value. A candidate is valued on top of everything already started, at the travel of its own working life
(appraisal year: opening + growth.appraise_after_opening): (gain + wider + any operating surplus) x 50 years
at 3%, over capital, carried at 3% from spending to opening, plus any operating deficit x the same. Its running
cost is what it adds across the whole network: the trains on its own links, and the longer or extra ones its
riders need elsewhere.

Order: radiating out from the biggest places. The hubs (cities of hub_pop or more; one near a bigger one shares
its turns) each take a first turn, the one whose line does the most good a year first; after that each turn goes
to the hub with the most people per turn taken. At its turn a hub builds its best-valued candidate whose new track leaves from its own network
(itself, or any station joined to it, within hub_reach_km), if that clears the floor ratio, or the lower
first_line_floor while no line reaches the hub yet; a hub with nothing above its bar passes, and can come back
as cities grow. Every section of a line has to pay: wherever a project is cut in two, each part must clear the
same bar on top of the other, so a good stretch can't carry a poor one (pays_throughout). After every rest_every hub turns, the rest of the
continent has a turn: the best candidate whose new track is all beyond any hub's reach. When every hub passes,
the best candidate anywhere above the floor is built.

Money. Year by year from budget.start, the budget rising to its full rate over ramp_years: a project spends its
capital evenly over its build years and starts in the first year the budget has room for it all; while the
project whose turn it is waits for money, nothing jumps ahead of it. A project must open by budget.end. Lines
others are already building (plan.committed) are taken as given, at no cost.
"""
from multiprocessing import Pool

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra

from na.model import Model

PATH_KM = 900
REST = "rest of the continent"

_M = None
_C = None


def candidates(M):
    """[frozenset of links]: the singles (under the state rule) and the big-city paths."""
    out = set()
    for i, l in enumerate(M.links):
        a, b = M.st[l["a"]], M.st[l["b"]]
        if a["kind"] != "major" and b["kind"] != "major" and (a["country"], a["state"]) != (b["country"], b["state"]):
            continue
        out.add(frozenset([i]))
    _, pred = M.times(range(len(M.links)), paths=True)
    major = [i for i, s in enumerate(M.sid) if M.st[s]["kind"] == "major"]
    lk = {}
    for i in range(len(M.links)):
        lk[(M.la[i], M.lb[i])] = lk[(M.lb[i], M.la[i])] = i
    for a in major:
        for b in major:
            if b <= a or M.st_km[a, b] > PATH_KM or pred[a, b] < 0:
                continue
            path, c = [], b
            while c != a:
                q = pred[a, c]
                path.append(lk[(q, c)])
                c = q
            out.add(frozenset(path))
    return sorted(out, key=lambda c: (len(c), sorted(c)))


def build_years(M, links):
    b = M.p["budget"]["build_years"]
    return int(min(b["max"], round(b["base"] + b["per_100km"] * float(M.track[list(links)].sum()) / 100)))


def carried(M, by):
    """What a dollar spent evenly over `by` years is worth when the line opens."""
    r = 1 + M.p["budget"]["discount"]
    return sum(r ** (k + 0.5) for k in range(by)) / by


def value(M, built, new, year, cache, committed=frozenset(), at_least=None):
    """(ratio, capital $M, gain+wider $M a year, fares - running costs $M a year, more rail trips a day) of adding
    `new` to `built`, at `year`'s travel. cache: {year: evaluation of built}. With at_least, None for a candidate
    that falls clearly short of that ratio even with only an hourly train on its own links."""
    pv = M.p["benefits"]["pv_factor"]
    if year not in cache:
        cache[year] = M.evaluate(built, year=year)
    cur = cache[year]
    km_before = float(M.track[list(built - committed)].sum()) if built - committed else 0.0
    cap = M.capital_of(new, built, km_before)
    cost = cap * carried(M, build_years(M, new))
    ev = M.evaluate(built | new, year=year, with_loads=at_least is None)
    gain = (ev["gain"] + ev["wider"] - cur["gain"] - cur["wider"]) * 365 / 1e6
    more = (ev["fares"] - cur["fares"]) * 365 / 1e6

    def ratio(margin):
        return (gain + max(margin, 0.0)) * pv / (cost + max(-margin, 0.0) * pv)
    if at_least is not None:
        if ratio(more - M.opex_year(new, np.zeros(len(M.links)))) < at_least:
            return None
        ev = M.evaluate(built | new, year=year)
    margin = more - (ev["opex"] - cur["opex"])
    return ratio(margin), cap, gain, margin, ev["rail"] - cur["rail"]


def in_order(M, links):
    """A path's links from one end to the other."""
    left, out = set(links), []
    deg = {}
    for i in left:
        for s in (M.la[i], M.lb[i]):
            deg[s] = deg.get(s, 0) + 1
    at = min(s for s, n in deg.items() if n == 1)
    while left:
        i = next(i for i in left if at in (M.la[i], M.lb[i]))
        left.remove(i)
        out.append(i)
        at = M.lb[i] if at == M.la[i] else M.la[i]
    return out


def pays_throughout(M, built, path, year, bar, committed):
    """Whether both parts of the path's new track clear the bar on top of each other, wherever it is cut."""
    new = [i for i in in_order(M, path) if i not in built]
    for c in range(1, len(new)):
        for part, rest in ((new[:c], new[c:]), (new[c:], new[:c])):
            if value(M, built | set(rest), set(part), year, {}, committed)[0] < bar:
                return False
    return True


def appraisal_year(M, t, by):
    g = M.p["growth"]
    return min(t + by + g["appraise_after_opening"], g["end"])


def _init(case, p):
    global _M, _C
    _M = Model(p=p, case=case)
    _C = candidates(_M)


def _score(args):
    built, committed, t, idx, floor, end = args
    cache, out = {}, []
    for k in idx:
        new = set(_C[k]) - built
        by = build_years(_M, new) if new else 0
        if not new or t + by > end:
            continue
        # an hourly train on the new links alone is nearly always the least a line can cost to run
        # (it can save a little elsewhere by taking riders off busy links): prune below 80% of the floor
        v = value(_M, built, new, appraisal_year(_M, t, by), cache, committed, at_least=0.8 * floor)
        if v and v[0] >= floor:
            out.append((k, *v, by))
    return out


def networks(M, built):
    """Station -> network id over the built links."""
    i = list(built)
    g = csr_matrix((np.ones(len(i)), (M.la[i], M.lb[i])), shape=(M.n_st, M.n_st))
    return connected_components(g, directed=False)[1]


def hubs_of(M):
    """[[station, ...]]: the hubs, biggest first, each with the smaller ones merged into it."""
    pl = M.p["plan"]
    pop = [M.st[s]["pop"] for s in M.sid]
    out = []
    for i in sorted((i for i in range(M.n_st) if pop[i] >= pl["hub_pop"]), key=lambda i: -pop[i]):
        home = next((h for h in out if M.st_km[h[0], i] <= pl["merge_km"]), None)
        if home:
            home.append(i)
        else:
            out.append([i])
    return sorted(out, key=lambda h: -sum(pop[i] for i in h))


def committed_links(M):
    """{link: opening year} of the lines others are already building."""
    name = {M.st[s]["name"]: i for i, s in enumerate(M.sid)}
    out = {}
    for a, b, year in M.p["plan"]["committed"]:
        ends = {name[a], name[b]}
        out[next(i for i in range(len(M.links)) if {int(M.la[i]), int(M.lb[i])} == ends)] = year
    return out


def allowance(M, per_year):
    """{year: $M}: the budget, ramping up."""
    b = M.p["budget"]
    return {y: per_year * min(1.0, (y - b["start"] + 1) / b["ramp_years"]) for y in range(b["start"], b["end"] + 1)}


def simulate(per_year, case=None, p=None, workers=4, log=print):
    """Build year by year under `per_year` ($M a year). Returns (Model, [project dicts])."""
    M = Model(p=p, case=case)
    C = candidates(M)
    b, pl = M.p["budget"], M.p["plan"]
    floor, first, start, end = b["floor_ratio"], b["first_line_floor"], b["start"], b["end"]
    hubs = hubs_of(M)
    people = [sum(M.st[M.sid[i]]["pop"] for i in h) for h in hubs]
    title = [M.st[M.sid[h[0]]]["name"] for h in hubs]
    near = [{s for s in range(M.n_st) if min(M.st_km[i, s] for i in h) <= pl["hub_reach_km"]} for h in hubs]
    reach = set().union(*near)
    log(f"{len(C)} candidates; {len(hubs)} hubs: " + ", ".join(title))
    left = allowance(M, per_year)
    committed = frozenset(committed_links(M))
    built, projects = set(committed), []
    turns, rest_turns, since_rest = [0] * len(hubs), 0, 0
    chunks = [list(range(k, len(C), workers * 4)) for k in range(workers * 4)]
    cheapest = min(float(M.capital[list(c)].sum()) / build_years(M, c) for c in C)
    with Pool(workers, initializer=_init, initargs=(case, M.p)) as pool:
        for t in range(start, end + 1):
            while left[t] >= cheapest:
                res = [x for part in pool.map(_score, [(built, committed, t, ch, min(first, floor), end) for ch in chunks]) for x in part]
                if not res:
                    break
                fresh = {x[0]: [i for i in C[x[0]] if i not in built] for x in res}
                ends = {k: set(M.la[v].tolist()) | set(M.lb[v].tolist()) for k, v in fresh.items()}
                net = networks(M, built)
                tried = {}

                def best(options, bar):
                    """The best-valued option above the bar whose every section pays."""
                    for x in sorted((x for x in options if x[1] >= bar), key=lambda x: -x[1]):
                        key = (x[0], bar)
                        if key not in tried:
                            tried[key] = pays_throughout(M, built, C[x[0]], appraisal_year(M, t, x[6]), bar, committed)
                        if tried[key]:
                            return x
                    return None
                turn, pick = None, None
                if since_rest >= pl["rest_every"]:
                    turn, pick = REST, best([x for x in res if not ends[x[0]] & reach], floor)
                    if pick is None:
                        since_rest = 0
                if pick is None:
                    on = M.stations_of(built)
                    bar = [floor if on & set(h) else first for h in hubs]
                    mine = [{s for s in near[h] if any(net[s] == net[i] for i in hubs[h])} for h in range(len(hubs))]
                    can = [[x for x in res if x[1] >= bar[h] and ends[x[0]] & mine[h]] for h in range(len(hubs))]
                    # yearly good of each waiting hub's best-valued line: the travellers', the public's, any surplus
                    good = [max(((x[1], x[3] + max(x[4], 0.0)) for x in c), default=(0, 0.0))[1] for c in can]
                    for h in sorted(range(len(hubs)), key=lambda h: (turns[h] > 0, -people[h] / (turns[h] + 1) if turns[h] else -good[h])):
                        turn, pick = h, best(can[h], bar[h])
                        if pick:
                            break
                if pick is None:
                    turn, pick = None, best(res, floor)
                if pick is None:
                    break
                k, r, cap, gain, margin, rail, by = pick
                per = cap / by
                if any(left[y] < per - 1e-6 for y in range(t, t + by)):
                    break                    # its turn holds until the money is there
                for y in range(t, t + by):
                    left[y] -= per
                built |= set(fresh[k])
                if turn == REST:
                    rest_turns, since_rest = rest_turns + 1, 0
                elif turn is not None:
                    turns[turn] += 1
                    since_rest += 1
                who = REST if turn == REST else title[turn] if turn is not None else None
                projects.append({"links": sorted(fresh[k]), "ratio": r, "capital": cap, "gain": gain, "margin": margin,
                                 "rail_day": rail, "start": t, "open": t + by, "years": by,
                                 "appraise": appraisal_year(M, t, by), "hub": who,
                                 "round": rest_turns if turn == REST else turns[turn] if turn is not None else None})
                log(f"  {len(projects):3d}. {t}-{t + by} {name(M, fresh[k])} ({who or 'best left'}): ratio {r:.2f}, ${cap / 1000:.1f}B")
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
