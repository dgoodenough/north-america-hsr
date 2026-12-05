"""The North America high-speed rail model: demand between zones, a network of candidate links, and
what a set of built links is worth.

Demand. US pairs: today's trips from the NextGen NHTS 2022 national data, by car, air and today's trains.
A Canadian or Mexican city makes the US rate of long trips per resident (times its country's trip_rate) and
spreads them over the cities and towns of the three countries the way US cities spread theirs, a
destination across a border counting at a factor (fit_destinations, demand). A pair's trips grow with the
product of its two ends' people (na/growth.py), at the gravity model's elasticity.

Mode choice is Texas Transit's pivot-point nested logit (texas/intercity.py), vectorized over every pair:
each pair keeps today's split, and the new train enters against the car from its time, cost and frequency,
in a nest with air, bus (Mexico) and today's trains. Where trains run today, it is valued as an improvement
on them (today's share plus the time it saves) if that is higher, and it replaces them. A zone reaches its
own metro's station, or else the nearest within reach_km, at local_kmh. A train stops at every station on
its way (stop_min each), runs at its links' speeds by terrain, and a trip waits half the headway, capped.
Fares: fixed + per km of the straight line between the stations x 1.15 (the track is a little longer).

Value a year: travellers' gain (the logsum, in dollars), wider benefits (cars and planes taken off,
agglomeration), and fares (net of today's trains' fares) less operating cost; the ratio is Texas's:
(gain + wider + any operating surplus) x 50 years at 3% over capital plus any operating deficit x the same.
"""
import csv
import json
import math
import os

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from na.geo import km
from na.growth import zone_factors

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLASSES = ("flat", "rolling", "mountain", "water")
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


def cpair(a, b):
    return "-".join(sorted((a, b)))


# ---------------------------------------------------------------- demand
def us_pairs():
    with open(os.path.join(ROOT, "data", "flows", "us_pairs.csv"), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fit_gravity(zones, rows, p):
    """ln(car + air trips a day) = c + a ln(pop_a pop_b) - g ln(km), fitted on US metro zone pairs fit_km
    apart whose zones both have fit_min_pop people (the Canadian and Mexican cities' threshold), weighted by
    trips so the big pairs that matter fit best; then c is moved so the fitted pairs' trips add up to what
    they carry today (a log fit alone predicts too few). Returns (c, a, g, r2, n)."""
    zi = {z["id"]: z for z in zones}
    lo, hi = p["gravity"]["fit_km"]
    X, y, w = [], [], []
    for r in rows:
        a, b = zi.get(r["zone_a"]), zi.get(r["zone_b"])
        if not a or not b or "NonMSA" in a["name"] or "NonMSA" in b["name"]:
            continue
        if min(a["pop"], b["pop"]) < p["gravity"]["fit_min_pop"]:
            continue
        d, t = float(r["km"]), float(r["car_day"]) + float(r["air_day"])
        if lo <= d <= hi and t > 0:
            X.append([1.0, math.log(a["pop"] * b["pop"]), -math.log(d)])
            y.append(math.log(t))
            w.append(t)
    X, y, w = np.array(X), np.array(y), np.sqrt(np.array(w))
    coef, *_ = np.linalg.lstsq(X * w[:, None], y * w, rcond=None)
    pred = X @ coef
    coef[0] += math.log(np.exp(y).sum() / np.exp(pred).sum())
    w2 = w ** 2
    r2 = 1 - (w2 * (y - pred) ** 2).sum() / (w2 * (y - (w2 * y).sum() / w2.sum()) ** 2).sum()   # trip-weighted
    return float(coef[0]), float(coef[1]), float(coef[2]), float(r2), len(y)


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
    """Where a city's long trips go, fitted on US metro zones of at least fit_min_pop people as origins and
    every US metro zone (down to the smallest metro areas, about 50,000 people) as destinations: p(j | i)
    is proportional to pop_j^alpha km^-gamma exp(-beta km / 1000) over destinations min_km to max_km away,
    by maximum likelihood on today's trips (beta held at 0 or more); and the trips a resident makes a day
    to those destinations (car + air, each pair's trips halved: the trips that leave home).
    Returns (alpha, gamma, beta, trips per resident a day, number of origins)."""
    from scipy.optimize import minimize
    dz = {z["id"]: z for z in zones if z["country"] == "US" and "NonMSA" not in z["name"]}
    ids = sorted(dz)
    ix = {z: k for k, z in enumerate(ids)}
    orig = np.array([dz[z]["pop"] >= p["gravity"]["fit_min_pop"] for z in ids])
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
    lp = np.log([dz[z]["pop"] for z in ids])
    lD = np.log(np.where(ok, D, 1.0))

    def nll(x):
        a, g, b = x
        u = np.where(ok, a * lp[None, :] - g * lD - b * D / 1000, -np.inf)
        m = u.max(axis=1, keepdims=True)
        logp = u - m - np.log(np.exp(u - m).sum(axis=1, keepdims=True))
        return -(T * np.where(ok, logp, 0.0)).sum() / T.sum()
    res = minimize(nll, [0.9, 1.5, 0.5], method="L-BFGS-B", bounds=[(0.1, 2), (0, 5), (0, 10)])
    pops = np.array([dz[z]["pop"] for z in ids], dtype=float)[orig]
    rate = T.sum() / pops.sum()
    return float(res.x[0]), float(res.x[1]), float(res.x[2]), float(rate), int(orig.sum())


def demand(zones, p):
    """Every pair of zones min_km to max_km apart: a dict of numpy arrays (zone indexes a, b; km; car, air
    and bus trips a day; work share; country of each end), and the fitted coefficients.

    US pairs are today's (NextGen). A Canadian or Mexican city's trips come from its people at the US
    rate per resident (times the country's trip_rate), spread over every city of fit_min_pop or more
    in the three countries as US cities spread theirs (fit_destinations), with a destination across a
    border counted at the border factor. A pair inside Canada or Mexico gets both its cities' trips to
    each other; a pair across a border gets the foreign city's trips twice (there and back: the US
    survey has no foreign trips). Each pair's trips split between road and air by the air-share curve
    fitted on the US pairs, and a road trip with a Mexican end is a bus trip at bus_share."""
    rows = us_pairs()
    grav = fit_gravity(zones, rows, p)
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
    al, ga, be, rate, _ = dest
    g = p["gravity"]
    fac = g["factor"]
    # destinations: every US metro zone and Canadian or Mexican city, and the smaller Canadian and Mexican
    # towns (no station: trips there leave the model, but they draw their share, as small US metros do)
    dests = [(i, z) for i, z in enumerate(zones) if "NonMSA" not in z["name"]] + [(None, x) for x in load_places()]
    foreign = [i for i, z in enumerate(zones) if z["country"] != "US"]
    trips = {}
    for i in foreign:
        zi_ = zones[i]
        ws, js = [], []
        for j, zj in dests:
            if j == i:
                continue
            d = km(zi_["at"], zj["at"])
            if p["min_km"] <= d <= p["max_km"]:
                c = cpair(zi_["country"], zj["country"])
                ws.append(fac[c] * zj["pop"] ** al * d ** -ga * math.exp(-be * d / 1000))
                js.append((j, d))
        ws = np.array(ws)
        out = rate * g["trip_rate"][zi_["country"]] * zi_["pop"]
        for (j, d), w in zip(js, ws / ws.sum()):
            if j is None:
                continue
            key = (min(i, j), max(i, j))
            twice = 2 if zones[j]["country"] == "US" else 1
            trips.setdefault(key, [d, 0.0])[1] += out * w * twice
    for (i, j), (d, t) in trips.items():
        s = 1 / (1 + math.exp(-(air[0] + air[1] * math.log(d))))
        A.append(i); B.append(j); D.append(d); C.append(t * (1 - s)); R.append(t * s); W.append(work); RL.append(0.0)
    A, B = np.array(A), np.array(B)
    ctry = np.array([z["country"] for z in zones])
    mx = (ctry[A] == "MX") | (ctry[B] == "MX")
    C, R = np.array(C), np.array(R)
    bus = np.where(mx, C * g["bus_share_mx"], 0.0)
    vf = p["value_factor"]
    vfac = np.minimum(np.array([vf[c] for c in ctry[A]]), np.array([vf[c] for c in ctry[B]]))
    return {"a": A, "b": B, "km": np.array(D), "car": C - bus, "air": R, "bus": bus, "rail0": np.array(RL), "work": np.array(W),
            "vfac": vfac}, {"gravity": grav, "destinations": dest, "air_share": air, "work_share": work}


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
    rate = {k: v[i] for k, v in cp["rates"].items() if not k.startswith("_")}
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
    def __init__(self, p=None, case=None):
        self.p = p or load_params()
        self.case = case
        self.st = load_stations()
        self.sid = list(self.st)
        self.si = {s: i for i, s in enumerate(self.sid)}
        self.zones = load_zones()
        self.links = load_links()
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
        # today's train time, station to station: Amtrak's timetable between the Northeast's metros
        # (data/flows/rail_today.csv), else the straight line x 1.15 at today_kmh
        self.t_old = d["km"] * 1.15 / h["today_kmh"] * 60
        now = {}
        with open(os.path.join(ROOT, "data", "flows", "rail_today.csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                now[frozenset((r["metro_a"], r["metro_b"]))] = float(r["minutes"])
        metro = [z["id"].split("_")[0] for z in self.zones]
        for k in np.nonzero(d["rail0"] > 0)[0]:
            key = frozenset((metro[d["a"][k]], metro[d["b"][k]]))
            if key in now:
                self.t_old[k] = now[key]
        self.air_frac = np.where(d["air"] + d["bus"] > 0, d["air"] / np.maximum(d["air"] + d["bus"], 1e-9), 1.0)
        self.trips0 = {"work": tot * d["work"], "nonwork": tot * (1 - d["work"])}
        self.trips = self.trips0
        self._growth = {}
        ctry = np.array([z["country"] for z in self.zones])
        bmin = p["gravity"]["border_min"]
        border = np.array([bmin.get(cpair(x, y), 0) if x != y else 0 for x, y in zip(ctry[d["a"]], ctry[d["b"]])], dtype=float)
        self.st_km = np.array([[km(tuple(pts[i]), tuple(pts[j])) for j in range(n)] for i in range(n)])
        self.fare = h["fare_fixed"] + h["fare_per_km"] * self.st_km[self.sa, self.sb] * 1.15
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

    def times(self, built):
        """Station-to-station minutes over the built links (inf where unconnected), stops included."""
        built = np.asarray(sorted(built), dtype=int)
        if not len(built):
            return None
        stop = self.p["hsr"]["stop_min"]
        w = self.mins[built] + stop
        m = csr_matrix((np.concatenate([w, w]), (np.concatenate([self.la[built], self.lb[built]]),
                                                  np.concatenate([self.lb[built], self.la[built]]))),
                       shape=(self.n_st, self.n_st))
        nodes = np.unique(np.concatenate([self.la[built], self.lb[built]]))
        T = np.full((self.n_st, self.n_st), np.inf)
        T[nodes] = dijkstra(m, directed=False, indices=nodes)
        return T - stop

    def trips_at(self, year=None):
        """Trips a day by purpose in `year` (None: today's): each pair's grows with the product of its
        two zones' people, at the gravity model's elasticity."""
        if year is None:
            return self.trips0
        year = min(int(year), self.p["growth"]["end"])
        if year not in self._growth:
            f = zone_factors(self.zones, self.p, year)
            g = (f[self.dem["a"]] * f[self.dem["b"]]) ** self.fits["gravity"][1]
            self._growth[year] = {k: v * g for k, v in self.trips0.items()}
        return self._growth[year]

    def evaluate(self, built, detail=False, year=None):
        """Totals a day for a set of built link indexes: rail trips (with induced), travellers' gain $,
        wider $, fares $; with detail, per-pair rail trips and minutes as well."""
        p, h = self.p, self.p["hsr"]
        T = self.times(built)
        out = {"rail": 0.0, "gain": 0.0, "car_vkm": 0.0, "air_pkm": 0.0, "fares": 0.0, "air_trips": 0.0}
        if T is None:
            out["wider"] = 0.0
            return out
        ivt = T[self.sa, self.sb]
        ok = np.isfinite(ivt) & (ivt > 0) & (ivt <= h["max_ride_min"])
        scale = p["nest_public_scale"]
        rail_pairs = np.zeros(len(ivt))
        old_rail = np.zeros(len(ivt))
        trips_y = self.trips_at(year)
        for pu in ("work", "nonwork"):
            bc = self.bc[pu][ok]
            bt = p["cost_coef_per_dollar"][pu] * p["purposes"][pu]["vot_per_hour"] / 60
            vr = bt * (ivt[ok] + p["out_of_vehicle_weight"] * self.ovt[ok]) + bc * self.fare[ok]
            lo = np.minimum(vr - self.vcar[pu][ok] + self.asc[ok], 50)
            sc, sp, so, af = self.s_car[ok], self.s_pub[ok], self.s_old[ok], self.air_frac[ok]
            # today's nest: air and bus (their split among themselves never changes, so they enter as one
            # share) and today's trains, at utilities that reproduce today's shares
            S0 = sp + so
            lS0 = np.log(np.maximum(S0, 1e-12))
            w_pub = scale * np.log(np.maximum(sp, 1e-12) / np.maximum(S0, 1e-12)) + lS0
            w_old = scale * np.log(np.maximum(so, 1e-12) / np.maximum(S0, 1e-12)) + lS0
            # the new train against car (Texas's model), or, where trains run today, today's train's
            # utility plus the time the new one saves (a pivot on what riders do now), whichever is higher;
            # it replaces today's train
            w_rail = np.log(sc) + lo
            w_rail = np.where(so > 0, np.maximum(w_rail, w_old + bt * (ivt[ok] - self.t_old[ok])), w_rail)
            t1 = np.exp(w_rail / scale)
            t2 = np.where(sp > 0, np.exp(w_pub / scale), 0.0)
            inc = scale * np.log(t1 + t2)
            nest = np.exp(inc) / (sc + np.exp(inc))
            within = t1 / (t1 + t2)
            rail = nest * within
            car_new, air_new = 1 - nest, nest * (1 - within) * af
            sa_ = sp * af
            trips = trips_y[pu][ok]
            gain = np.log(sc + np.exp(inc)) - np.log(sc + S0)
            old_rail[ok] += trips * so
            out["gain"] += float((trips * gain / np.abs(bc)).sum())
            rt = trips * rail
            rail_pairs[ok] += rt
            dk = self.dem["km"][ok]
            out["car_vkm"] += float((trips * (sc - car_new) * dk * p["benefits"]["car_circuity"] / p["benefits"]["car_occupancy"]).sum())
            out["air_pkm"] += float((trips * (sa_ - air_new) * dk).sum())
            out["air_trips"] += float((trips * (sa_ - air_new)).sum())
        rail_all = rail_pairs * (1 + h["induced_share"])
        out["rail"] = float(rail_all.sum())
        # net of the fares today's riders already pay on the trains it replaces (at the new fare: a transfer)
        out["fares"] = float((rail_all * self.fare).sum() - (old_rail * self.fare).sum())
        b = p["benefits"]
        out["wider"] = out["car_vkm"] * b["car_externality_per_vkm"] + out["air_pkm"] * b["air_externality_per_pkm"] \
            + b["agglomeration_share"] * out["gain"]
        if detail:
            out["pair_rail"], out["pair_min"], out["ok"] = rail_all, ivt, ok
        return out

    def opex_year(self, links, trains_per_day=None):
        """$M a year to run trains over the links (trains_per_day each way: an hourly service by default,
        or a per-link array) and keep up the track."""
        cp = self.p["costs"]
        links = np.asarray(sorted(links), dtype=int)
        if not len(links):
            return 0.0
        tpd = cp["service_hours"] if trains_per_day is None else trains_per_day
        f = self.opex_factor[links]
        return float((2 * tpd * self.track[links] * 365 * cp["opex_per_train_km"] * f).sum() / 1e6
                     + (self.track[links] * f).sum() * cp["maintenance_per_km"])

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
        return (float(self.capital[new].sum()) + sts) * learning(km_before, self.p)
