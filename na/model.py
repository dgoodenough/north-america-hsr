"""The North America high-speed rail model: demand between zones, a network of candidate links, and
what a set of built links is worth.

Demand. US pairs: the NextGen NHTS 2022 national data's trips of 50 miles or more, by car, air and today's
trains. A Canadian or Mexican city makes long trips at the rate US cities as well placed do (a city with
little near it makes fewer), times its country's trip_rate, and spreads them over the cities and towns of the
three countries the way US cities spread theirs (fit_destinations, demand). Growth holds each resident's
trips steady: a pair grows with its two cities' people against what else each could visit (trips_at).

Mode choice is Texas Transit's pivot-point nested logit (texas/intercity.py), vectorized over every pair:
each pair keeps today's split, and the new train enters against the car from its time, cost and frequency,
in a nest with air, bus (Mexico) and today's trains. Where trains run today, it is valued as an improvement
on them (today's share plus the time it saves), and it replaces them. Elsewhere, and in part where today's
riders are thinly counted, its constant against
the car is fitted on corridors with trains today (study/calibrate.py). A zone reaches its own metro's station
(access_min and egress_min cover the way there), or else the nearest within reach_km, at local_kmh. A train
stops at every station on its way (stop_min each), runs at its links' speeds by terrain, and a trip waits half
the headway, capped. Fares: fixed + per km of the straight line between the stations x 1.15, times fare_factor.

Value a year: travellers' gain (the logsum, in dollars), wider benefits (cars and planes taken off,
agglomeration), and fares less running costs, with trains sized to each link's load (trains, opex_year). The
trains it replaces take their fares and their costs with them, taken as equal.
"""
import csv
import json
import math
import os

import numpy as np
from scipy.optimize import minimize
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from na.geo import km
from na.growth import ramp, zone_factors

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLASSES = ("flat", "rolling", "mountain", "water")
CITY_STATE = {"US19340": "IA"}      # Davenport: more of its metro area is in Illinois, but the city is in Iowa
CASE = {"low": 0, "central": 1, "high": 2}


def load_params(path=os.path.join(ROOT, "na", "params.json")):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_stations():
    out = {}
    with open(os.path.join(ROOT, "data", "zones", "stations.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["station_id"]] = {"name": r["name"], "country": r["country"], "state": r["state"], "pop": int(r["pop"]),
                                    "lat": float(r["lat"]), "lon": float(r["lon"]), "kind": r["kind"]}
    return out


def load_zones():
    with open(os.path.join(ROOT, "data", "zones", "zones.csv"), encoding="utf-8") as f:
        return [{"id": r["zone_id"], "name": r["name"], "country": r["country"], "station": r["station_id"],
                 "pop": int(r["pop"]), "at": (float(r["lat"]), float(r["lon"])),
                 "trend": float(r["trend"]) if r["trend"] else None} for r in csv.DictReader(f)]


def load_links():
    with open(os.path.join(ROOT, "data", "network", "links.json"), encoding="utf-8") as f:
        return json.load(f)["links"]


def load_all_aboard():
    """What the All Aboard plan adds: stations, links and stops on lines already there (tools/build_all_aboard.py)."""
    with open(os.path.join(ROOT, "data", "network", "all_aboard.json"), encoding="utf-8") as f:
        return json.load(f)


def cpair(a, b):
    return "-".join(sorted((a, b)))


# ---------------------------------------------------------------- demand
def us_pairs():
    with open(os.path.join(ROOT, "data", "flows", "us_pairs.csv"), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fit_air_share(rows):
    """Air's share of car + air by distance: logit(share) = u + v ln(km), fitted trip-weighted on US pairs
    in 100 km bands from 100 to 2,500 km. Returns (u, v)."""
    bands = {}
    for r in rows:
        d = float(r["km"])
        if 100 <= d < 2500:
            k = int(d // 100)
            c, a = bands.get(k, (0.0, 0.0))
            bands[k] = (c + float(r["car_day"]), a + float(r["air_day"]))
    X, y, w = [], [], []
    for k, (c, a) in bands.items():
        s = a / (c + a)
        if 0 < s < 1:
            X.append([1.0, math.log((k + 0.5) * 100)])
            y.append(math.log(s / (1 - s)))
            w.append(math.sqrt(c + a))
    X, y, w = np.array(X), np.array(y), np.array(w)
    coef, *_ = np.linalg.lstsq(X * w[:, None], y * w, rcond=None)
    return float(coef[0]), float(coef[1])


def load_places():
    with open(os.path.join(ROOT, "data", "zones", "places.csv"), encoding="utf-8") as f:
        return [{"name": r["name"], "country": r["country"], "pop": int(r["pop"]), "at": (float(r["lat"]), float(r["lon"]))}
                for r in csv.DictReader(f)]


def fit_destinations(zones, rows, p):
    """Where a city's long trips go, and how many it makes, fitted on US metro zones of at least fit_min_pop
    people as origins and every US metro zone (down to about 50,000 people) as destinations.

    Where: p(j | i) is proportional to pop_j^alpha km^-gamma exp(-beta km / 1000) over destinations min_km to
    max_km away, by maximum likelihood on today's trips (beta held at 0 or more).
    How many: ln(trips a resident a day) = c + e ln(accessibility), accessibility being the sum of those
    weights: a city with little around it makes fewer long trips (people-weighted least squares).
    Returns {alpha, gamma, beta, c, e, rate (the US average), n}."""
    dz = {z["id"]: z for z in zones if z["country"] == "US" and "NonMSA" not in z["name"]}
    ids = sorted(dz)
    ix = {z: k for k, z in enumerate(ids)}
    pop = np.array([dz[z]["pop"] for z in ids], dtype=float)
    orig = pop >= p["gravity"]["fit_min_pop"]
    n = len(ids)
    T = np.zeros((n, n))
    D = np.array([[km(dz[a]["at"], dz[b]["at"]) for b in ids] for a in ids])
    for r in rows:
        if r["zone_a"] in ix and r["zone_b"] in ix:
            t = float(r["car_day"]) + float(r["air_day"])
            a, b = ix[r["zone_a"]], ix[r["zone_b"]]
            T[a, b] += t / 2
            T[b, a] += t / 2
    ok = (D >= p["min_km"]) & (D <= p["max_km"])
    T, D, ok = np.where(ok, T, 0.0)[orig], D[orig], ok[orig]
    lp, lD = np.log(pop), np.log(np.where(ok, D, 1.0))

    def util(x):
        return np.where(ok, x[0] * lp[None, :] - x[1] * lD - x[2] * D / 1000, -np.inf)

    def nll(x):
        u = util(x)
        m = u.max(axis=1, keepdims=True)
        logp = u - m - np.log(np.exp(u - m).sum(axis=1, keepdims=True))
        return -(T * np.where(ok, logp, 0.0)).sum() / T.sum()
    x = minimize(nll, [0.9, 1.5, 0.5], method="L-BFGS-B", bounds=[(0.1, 2), (0, 5), (0, 10)]).x
    P = pop[orig]
    e, c = np.polyfit(np.log(np.exp(util(x)).sum(axis=1)), np.log(T.sum(axis=1) / P), 1, w=np.sqrt(P))
    return {"alpha": float(x[0]), "gamma": float(x[1]), "beta": float(x[2]), "c": float(c), "e": float(e),
            "rate": float(T.sum() / P.sum()), "n": int(orig.sum())}


def foreign_trips(zones, p, dest):
    """{(i, j): [km, trips a day]} for every pair with a Canadian or Mexican end, and the border factor.

    Each foreign city's trips: its people, at the US rate for its accessibility, times its country's
    trip_rate, over every US metro zone, Canadian and Mexican city, and the smaller Canadian and Mexican towns
    (no station: trips there leave the model, but draw their share as small US metros do). A destination
    across a border counts at one factor, solved so that us_trip_share of Canadian long trips go to the US.
    A pair inside Canada or Mexico gets both cities' trips to each other; one across the US border gets the
    foreign city's trips twice (there and back: the US survey has no foreign trips)."""
    g = p["gravity"]
    dests = [(i, z) for i, z in enumerate(zones) if "NonMSA" not in z["name"]] + [(None, x) for x in load_places()]
    dc = np.array([z["country"] for _, z in dests])
    dw = np.array([z["pop"] for _, z in dests], dtype=float) ** dest["alpha"]
    foreign = [i for i, z in enumerate(zones) if z["country"] != "US"]
    dist = np.array([[km(zones[i]["at"], z["at"]) for _, z in dests] for i in foreign])
    ok = (dist >= p["min_km"]) & (dist <= p["max_km"])
    base = np.where(ok, dw[None, :] * np.where(ok, dist, 1.0) ** -dest["gamma"] * np.exp(-dest["beta"] * dist / 1000), 0.0)
    own = np.array([zones[i]["country"] for i in foreign])
    people = np.array([zones[i]["pop"] * g["trip_rate"][zones[i]["country"]] for i in foreign], dtype=float)

    def flows(f):
        w = base * np.where(dc[None, :] == own[:, None], 1.0, f)
        acc = w.sum(axis=1)
        out = people * np.exp(dest["c"]) * np.maximum(acc, 1e-12) ** dest["e"]
        return out[:, None] * w / np.maximum(acc, 1e-12)[:, None]
    ca, us = own == "CA", dc == "US"
    lo, hi = 1e-4, 1.0
    for _ in range(40):
        f = math.sqrt(lo * hi)
        t = flows(f)[ca]
        lo, hi = (f, hi) if t[:, us].sum() / t.sum() < g["us_trip_share"] else (lo, f)
    T, trips = flows(f), {}
    for r, i in enumerate(foreign):
        for k, (j, z) in enumerate(dests):
            if j is not None and T[r, k] > 0:
                trips.setdefault((min(i, j), max(i, j)), [dist[r, k], 0.0])[1] += T[r, k] * (2 if z["country"] == "US" else 1)
    return trips, f


def demand(zones, p):
    """Every pair of zones min_km to max_km apart: a dict of numpy arrays (zone indexes a, b; km; car, air, bus
    and today's rail trips a day; work share; the value-of-money factor), and the fitted coefficients. US pairs
    are the survey's; pairs with a foreign end are foreign_trips, split between road and air by the air-share
    curve fitted on the US pairs, a road trip with a Mexican end going by bus at bus_share_mx."""
    rows = us_pairs()
    dest = fit_destinations(zones, rows, p)
    air = fit_air_share(rows)
    work = sum(float(r["work_share"]) * float(r["trips_day"]) for r in rows) / sum(float(r["trips_day"]) for r in rows)
    zi = {z["id"]: i for i, z in enumerate(zones)}
    A, B, D, C, R, W, RL = [], [], [], [], [], [], []
    for r in rows:
        if r["zone_a"] in zi and r["zone_b"] in zi and float(r["km"]) <= p["max_km"]:
            A.append(zi[r["zone_a"]]); B.append(zi[r["zone_b"]]); D.append(float(r["km"]))
            C.append(float(r["car_day"])); R.append(float(r["air_day"])); W.append(float(r["work_share"]))
            RL.append(float(r["rail_day"]))
    trips, border = foreign_trips(zones, p, dest)
    for (i, j), (d, t) in trips.items():
        s = 1 / (1 + math.exp(-(air[0] + air[1] * math.log(d))))
        A.append(i); B.append(j); D.append(d); C.append(t * (1 - s)); R.append(t * s); W.append(work); RL.append(0.0)
    A, B = np.array(A), np.array(B)
    ctry = np.array([z["country"] for z in zones])
    mx = (ctry[A] == "MX") | (ctry[B] == "MX")
    C, R = np.array(C), np.array(R)
    bus = np.where(mx, C * p["gravity"]["bus_share_mx"], 0.0)
    vf = p["value_factor"]
    vfac = np.minimum(np.array([vf[c] for c in ctry[A]]), np.array([vf[c] for c in ctry[B]]))
    return {"a": A, "b": B, "km": np.array(D), "car": C - bus, "air": R, "bus": bus, "rail0": np.array(RL), "work": np.array(W),
            "vfac": vfac}, {"destinations": dest, "border_factor": border, "air_share": air, "work_share": work}


def link_geometry(link, p):
    """(track km, minutes) of a link: each terrain class's km x its circuity, run at its speed."""
    c = p["costs"]["circuity"]
    sp = p["hsr"]["speed_kmh"]
    track = sum(link["km"][k] * c[k] for k in CLASSES)
    mins = sum(link["km"][k] * c[k] / sp[k] * 60 for k in CLASSES)
    return track, mins


def link_capital(link, st, p, case=None):
    """$M of a link's track: approaches out of each end (a big city's urban and town approach, a mid-size
    city's, a town's) at their rates, the rest at its terrain classes' rates, in proportion."""
    cp = p["costs"]
    i = CASE[case or cp["case"]]
    rate = {k: v[i] * cp["multiplier"] for k, v in cp["rates"].items() if not k.startswith("_")}
    ap = cp["approach_km"]
    track, _ = link_geometry(link, p)
    cost, approach = 0.0, 0.0
    for s in (st[link["a"]], st[link["b"]]):
        half = track / 2
        if s["kind"] == "major":
            u = min(ap["urban"], half)
            t = min(ap["town_big"], half - u)
            cost += u * rate["urban"] + t * rate["town"]
            approach += u + t
        elif s["pop"] >= 500_000:
            m = min(ap["mid"], half)
            cost += m * rate["mid"]
            approach += m
        else:
            t = min(ap["town_minor"], half)
            cost += t * rate["town"]
            approach += t
    rural = max(0.0, track - approach)
    cls_km = {k: link["km"][k] * cp["circuity"][k] for k in CLASSES}
    tot = sum(cls_km.values()) or 1.0
    cost += sum(rural * cls_km[k] / tot * rate[k] for k in CLASSES)
    cf = cp["country_factor"]
    return cost * (cf[st[link["a"]]["country"]]["capital"] + cf[st[link["b"]]["country"]]["capital"]) / 2


def learning(km_before, p):
    lc = p["costs"]["learning"]
    if not lc["on"] or km_before <= lc["from_km"]:
        return 1.0
    return max(lc["floor"], lc["per_doubling"] ** math.log2(km_before / lc["from_km"]))


# ---------------------------------------------------------------- the network model
class Model:
    def __init__(self, p=None, case=None, aboard=False):
        self.p = p or load_params()
        self.case = case
        self.st = load_stations()
        if aboard:       # its stations and links come after the rest, so every other number stays the same
            self.st.update(load_all_aboard()["stations"])
        self.sid = list(self.st)
        self.si = {s: i for i, s in enumerate(self.sid)}
        self.zones = load_zones()
        self.links = load_links() + (load_all_aboard()["links"] if aboard else [])
        self.dem, self.fits = demand(self.zones, self.p)
        geo = [link_geometry(l, self.p) for l in self.links]
        self.track = np.array([g[0] for g in geo])
        self.mins = np.array([g[1] for g in geo])
        self.capital = np.array([link_capital(l, self.st, self.p, case) for l in self.links])
        self.la = np.array([self.si[l["a"]] for l in self.links])
        self.lb = np.array([self.si[l["b"]] for l in self.links])
        # a link across a border carries the border check (pre-clearance, as Amtrak Cascades): a train pays it
        # where it crosses, so a domestic trip never routes through another country for free
        bmin = self.p["gravity"]["border_min"]
        ca = [self.st[l["a"]]["country"] for l in self.links]
        cb = [self.st[l["b"]]["country"] for l in self.links]
        self.border = np.array([bmin.get(cpair(x, y), 0) if x != y else 0 for x, y in zip(ca, cb)], dtype=float)
        self.mins = self.mins + self.border
        # what it costs to build and run in each country, as a share of US costs; a border link at the average
        cf = self.p["costs"]["country_factor"]
        self.opex_factor = np.array([(cf[x]["opex"] + cf[y]["opex"]) / 2 for x, y in zip(ca, cb)])
        self._prepare()

    def _prepare(self):
        p, h, d = self.p, self.p["hsr"], self.dem
        n = len(self.sid)
        # each zone's station and the km to it
        zs, zk = [], []
        pts = np.array([[self.st[s]["lat"], self.st[s]["lon"]] for s in self.sid])
        for z in self.zones:
            if "NonMSA" in z["name"]:
                # the rest of a state: people spread over a region far wider than a station's reach, with no
                # centre to pin a station distance on (and Canada and Mexico have only their cities as zones)
                zs.append(-1); zk.append(0.0)
            elif z["station"] and z["station"] in self.si:
                # its own metro's station: access_min covers getting there, as for a metro all in one state
                # (NextGen splits metros by state, and a split part's centre can sit 30-100 km from the station)
                zs.append(self.si[z["station"]]); zk.append(0.0)
            else:
                ds = [km(z["at"], tuple(q)) for q in pts]
                j = int(np.argmin(ds))
                zs.append(j if ds[j] <= h["reach_km"] else -1); zk.append(ds[j])
        zs, zk = np.array(zs), np.array(zk)
        # today's trains, and trips by every pair, before the pairs no station serves are left out
        metro = [z["id"].split("_")[0] for z in self.zones]
        now = {}
        with open(os.path.join(ROOT, "data", "flows", "rail_today.csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                now[frozenset((r["metro_a"], r["metro_b"]))] = (float(r["minutes"]), float(r["riders_day"] or 0), float(r["trust"]))
        d["t_old"], d["trust"] = np.zeros(len(d["a"])), np.zeros(len(d["a"]))
        nz = len(self.zones)
        us = np.array([z["country"] == "US" for z in self.zones])
        for k in np.nonzero(us[d["a"]] & us[d["b"]] & (d["km"] <= 700))[0]:
            t = now.get(frozenset((metro[d["a"][k]], metro[d["b"][k]])))
            if t:
                d["t_old"][k], d["trust"][k] = t[0], t[2]
                if t[1]:
                    d["rail0"][k] = t[1]     # trains newer than the 2022 survey (Brightline to Orlando)
        allt = d["car"] + d["air"] + d["bus"] + d["rail0"]
        self._all = (d["a"], d["b"], allt, np.bincount(d["a"], allt, nz) + np.bincount(d["b"], allt, nz))
        sa, sb = zs[d["a"]], zs[d["b"]]
        keep = (sa >= 0) & (sb >= 0) & (sa != sb)
        for k in list(d):
            d[k] = d[k][keep]
        self.sa, self.sb = sa[keep], sb[keep]
        self.acc = (zk[d["a"]] + zk[d["b"]]) / h["local_kmh"] * 60
        tot = d["car"] + d["air"] + d["bus"] + d["rail0"]
        self.s_car = np.clip(d["car"] / tot, 1e-3, 1.0)
        self.s_old = np.clip(d["rail0"] / tot, 0.0, 1.0)          # today's trains (Amtrak, commuter rail)
        self.s_pub = np.clip(1 - self.s_car - self.s_old, 0.0, 1.0)   # air and bus: with today's trains, the nest rail joins
        # today's train, station to station (data/flows/rail_today.csv), and how far to trust its riders as the
        # starting point: 1 in the Northeast and for Brightline (well counted), half on the corridors where the
        # survey's count is thin, 0 with no timetable
        self.t_old, self.trust = d["t_old"], np.where(d["rail0"] > 0, d["trust"], 0.0)
        self.air_frac = np.where(d["air"] + d["bus"] > 0, d["air"] / np.maximum(d["air"] + d["bus"], 1e-9), 1.0)
        self.trips0 = {"work": tot * d["work"], "nonwork": tot * (1 - d["work"])}
        self.trips = self.trips0
        self._growth = {}
        ctry = np.array([z["country"] for z in self.zones])
        bmin = p["gravity"]["border_min"]
        border = np.array([bmin.get(cpair(x, y), 0) if x != y else 0 for x, y in zip(ctry[d["a"]], ctry[d["b"]])], dtype=float)
        self.st_km = np.array([[km(tuple(pts[i]), tuple(pts[j])) for j in range(n)] for i in range(n)])
        ff = h["fare_factor"]
        self.fare = (h["fare_fixed"] + h["fare_per_km"] * self.st_km[self.sa, self.sb] * 1.15) \
            * np.array([ff.get(cpair(x, y), 1.0) for x, y in zip(ctry[d["a"]], ctry[d["b"]])])
        c = p["car"]
        road = d["km"] * c["circuity"]
        self.bc, self.vcar = {}, {}
        for pu in ("work", "nonwork"):
            bc = p["cost_coef_per_dollar"][pu] / d["vfac"]
            bt = p["cost_coef_per_dollar"][pu] * p["purposes"][pu]["vot_per_hour"] / 60   # minutes: same everywhere
            self.bc[pu] = bc
            cost = road * c["cost_per_vehicle_km"] / p["purposes"][pu]["occupancy"]
            ivt = road / c["speed_kmh"] * 60 + border
            self.vcar[pu] = bt * (ivt + p["out_of_vehicle_weight"] * c["terminal_min"]) + bc * cost
        dist = d["km"]
        self.asc = np.where(dist >= h["asc_ref_km"], h["asc_vs_car"],
                            h["asc_vs_car"] - h["asc_per_ln_km"] * np.log(h["asc_ref_km"] / np.minimum(dist, h["asc_ref_km"])))
        wait = min(h["headway_min"] / 2, h["max_wait_min"])
        self.ovt = h["access_min"] + h["egress_min"] + h["terminal_min"] + wait + self.acc   # border: on the links
        self.n_st = n

    def times(self, built, paths=False):
        """Station-to-station minutes over the built links (inf where unconnected), stops included; with paths,
        also each origin's predecessor on the fastest path (negative: none)."""
        built = np.asarray(sorted(built), dtype=int)
        if not len(built):
            return (None, None) if paths else None
        stop = self.p["hsr"]["stop_min"]
        w = self.mins[built] + stop
        m = csr_matrix((np.concatenate([w, w]), (np.concatenate([self.la[built], self.lb[built]]),
                                                  np.concatenate([self.lb[built], self.la[built]]))),
                       shape=(self.n_st, self.n_st))
        nodes = np.unique(np.concatenate([self.la[built], self.lb[built]]))
        T = np.full((self.n_st, self.n_st), np.inf)
        if not paths:
            T[nodes] = dijkstra(m, directed=False, indices=nodes)
            return T - stop
        T[nodes], pred = dijkstra(m, directed=False, indices=nodes, return_predecessors=True)
        P = np.full((self.n_st, self.n_st), -1)
        P[nodes] = pred
        return T - stop, P

    def trips_at(self, year=None):
        """Trips a day by purpose in `year` (None: today's), by the growth-factor (Fratar) method: a pair grows
        with both cities' people, scaled back by how much the rest of each city's destinations grow, so that a
        resident's long trips stay as many as today."""
        if year is None:
            return self.trips0
        year = min(int(year), self.p["growth"]["end"])
        if year not in self._growth:
            f = zone_factors(self.zones, self.p, year)
            a, b, t, ends = self._all
            n = len(self.zones)
            grown = np.bincount(a, t * f[b], n) + np.bincount(b, t * f[a], n)
            L = np.where(grown > 0, ends / np.maximum(grown, 1e-12), 1.0)
            a, b = self.dem["a"], self.dem["b"]
            g = f[a] * f[b] * (L[a] + L[b]) / 2 * (1 + ramp(self.p["growth"].get("trips_a_person"), year))
            self._growth[year] = {k: v * g for k, v in self.trips0.items()}
        return self._growth[year]

    def loads(self, pair_rail, P):
        """Rail trips a day on every link (both directions), each pair by its fastest path (P: times' predecessors)."""
        n = self.n_st
        F = np.bincount(self.sa * n + self.sb, pair_rail, n * n).reshape(n, n)
        F = np.where(P >= 0, F, 0.0)
        depth, at = np.zeros((n, n), dtype=int), np.where(P >= 0, P, -1)
        while (at >= 0).any():
            depth += at >= 0
            at = np.where(at >= 0, np.take_along_axis(P, np.maximum(at, 0), axis=1), -1)
        out = np.zeros(n * n)
        for k in range(depth.max(), 0, -1):
            r, t = np.nonzero((depth == k) & (F > 0))
            q, v = P[r, t], F[r, t]
            np.add.at(F, (r, q), v)
            out += np.bincount(q * n + t, v, n * n)
        return out[self.la * n + self.lb] + out[self.lb * n + self.la]

    def evaluate(self, built, detail=False, year=None, with_loads=True):
        """Totals a day for a set of built link indexes: rail trips (with induced), travellers' gain $,
        wider $, fares $; each link's load; and running costs, $M a year, for the trains those loads need. With
        detail, per-pair rail trips and minutes as well."""
        p, h = self.p, self.p["hsr"]
        T, P = self.times(built, paths=True)
        out = {"rail": 0.0, "gain": 0.0, "car_vkm": 0.0, "air_pkm": 0.0, "fares": 0.0, "air_trips": 0.0}
        if T is None:
            out["wider"], out["opex"], out["load"] = 0.0, 0.0, np.zeros(len(self.links))
            return out
        ivt = T[self.sa, self.sb]
        ok = np.isfinite(ivt) & (ivt > 0) & (ivt <= h["max_ride_min"])
        scale = p["nest_public_scale"]
        rail_pairs = np.zeros(len(ivt))
        trips_y = self.trips_at(year)
        warmer = ramp(h.get("appeal_growth"), year)   # rail's pull growing with habit (the rosy case only)
        for pu in ("work", "nonwork"):
            bc = self.bc[pu][ok]
            bt = p["cost_coef_per_dollar"][pu] * p["purposes"][pu]["vot_per_hour"] / 60
            vr = bt * (ivt[ok] + p["out_of_vehicle_weight"] * self.ovt[ok]) + bc * self.fare[ok]
            lo = np.minimum(vr - self.vcar[pu][ok] + self.asc[ok] + warmer, 50)
            sc, sp, so, af = self.s_car[ok], self.s_pub[ok], self.s_old[ok], self.air_frac[ok]
            # today's nest: air and bus (their split among themselves never changes, so they enter as one
            # share) and today's trains, at utilities that reproduce today's shares
            S0 = sp + so
            lS0 = np.log(np.maximum(S0, 1e-12))
            w_pub = scale * np.log(np.maximum(sp, 1e-12) / np.maximum(S0, 1e-12)) + lS0
            w_old = scale * np.log(np.maximum(so, 1e-12) / np.maximum(S0, 1e-12)) + lS0
            car0, air0 = sc, sp * af
            if warmer:   # today's trains win riders too: only what the new line adds counts as its own
                w_old = w_old + warmer
                e_pub, e_old = np.where(sp > 0, np.exp(w_pub / scale), 0.0), np.where(so > 0, np.exp(w_old / scale), 0.0)
                S0 = (e_pub + e_old) ** scale
                car0 = sc / (sc + S0)
                air0 = S0 / (sc + S0) * e_pub / np.maximum(e_pub + e_old, 1e-300) * af
            # the new train against the car, by the fitted constant (keeping at least today's riders); where a
            # train with a timetable runs today, also today's train's utility plus the time the new one saves
            # (a pivot on what riders do now), the two averaged by trust. It replaces today's train
            w_rail = np.log(sc) + lo
            w_rail = np.where(so > 0, np.maximum(w_rail, w_old), w_rail)
            pivot = w_old + bt * (ivt[ok] - self.t_old[ok])
            w_rail = np.where(self.trust[ok] > 0, self.trust[ok] * pivot + (1 - self.trust[ok]) * w_rail, w_rail)
            t1 = np.exp(w_rail / scale)
            t2 = np.where(sp > 0, np.exp(w_pub / scale), 0.0)
            inc = scale * np.log(t1 + t2)
            nest = np.exp(inc) / (sc + np.exp(inc))
            within = t1 / (t1 + t2)
            rail = nest * within
            car_new, air_new = 1 - nest, nest * (1 - within) * af
            trips = trips_y[pu][ok]
            gain = np.log(sc + np.exp(inc)) - np.log(sc + S0)
            out["gain"] += float((trips * gain / np.abs(bc)).sum())
            rt = trips * rail
            rail_pairs[ok] += rt
            dk = self.dem["km"][ok]
            out["car_vkm"] += float((trips * (car0 - car_new) * dk * p["benefits"]["car_circuity"] / p["benefits"]["car_occupancy"]).sum())
            out["air_pkm"] += float((trips * (air0 - air_new) * dk).sum())
            out["air_trips"] += float((trips * (air0 - air_new)).sum())
        rail_all = rail_pairs * (1 + h["induced_share"])
        out["rail"] = float(rail_all.sum())
        # today's riders' fares are not new money, but the trains they ride today stop costing money too: taken
        # as equal (Amtrak's Northeast trains about cover their running costs, others fall short)
        out["fares"] = float((rail_all * self.fare).sum())
        b = p["benefits"]
        out["wider"] = out["car_vkm"] * b["car_externality_per_vkm"] + out["air_pkm"] * b["air_externality_per_pkm"] \
            + b["agglomeration_share"] * out["gain"]
        if with_loads:
            out["load"] = self.loads(rail_all, P)
            out["opex"] = self.opex_year(built, out["load"])
        if detail:
            out["pair_rail"], out["pair_min"], out["ok"] = rail_all, ivt, ok
        return out

    def trains(self, load):
        """(trains each way a day, double-length?, cost in single-train units) for loads of `load` riders a day,
        both directions: at least one an hour, single (seats) or double-length, whichever costs less to run."""
        cp = self.p["costs"]
        need = np.asarray(load, dtype=float) / 2 / (cp["seats"] * cp["load_factor"])
        one, two = np.maximum(cp["service_hours"], need), np.maximum(cp["service_hours"], need / 2)
        double = two * cp["double_cost"] < one
        return np.where(double, two, one), double, np.where(double, two * cp["double_cost"], one)

    def opex_year(self, links, load):
        """$M a year to run the links' trains, sized to their loads (an array over every link), and keep up the track."""
        cp = self.p["costs"]
        links = np.asarray(sorted(links), dtype=int)
        if not len(links):
            return 0.0
        track = self.track[links] * self.opex_factor[links]
        return float((2 * self.trains(load[links])[2] * track).sum() * 365 * cp["opex_per_train_km"] / 1e6
                     + track.sum() * cp["maintenance_per_km"])

    def stations_of(self, links):
        links = list(links)
        return set(self.la[links]) | set(self.lb[links]) if links else set()

    def capital_of(self, new, built, km_before=0.0):
        """$M to build links `new` on top of `built`: their track, and stations not yet built."""
        new = [i for i in new if i not in built]
        have = self.stations_of(built)
        stc = self.p["costs"]["station_musd"]
        cf = self.p["costs"]["country_factor"]
        sts = sum(stc[self.st[self.sid[s]]["kind"]] * cf[self.st[self.sid[s]]["country"]]["capital"]
                  for s in self.stations_of(new) - have)
        return (float(self.capital[new].sum()) + sts * self.p["costs"]["multiplier"]) * learning(km_before, self.p)
