"""The North America high-speed rail model: demand between zones, a network of candidate links, and
what a set of built links is worth.

Demand. US pairs: today's trips from the NextGen NHTS 2022 national data (car and air; today's rail
riders are left out, so the Northeast Corridor's existing riders are not counted as gaining). Pairs with
a Canadian or Mexican end: a gravity model fitted on the US metro pairs, times a factor by country pair
(params.json gravity), split between car and air by a curve fitted on the US pairs' air share by distance.

Mode choice is Texas Transit's pivot-point nested logit (texas/intercity.py), vectorized over every pair:
each pair keeps today's car/air split, and rail enters against car from its time, cost and frequency, in a
nest with air. A zone reaches its own metro's station, or else the nearest within reach_km, at local_kmh.
A train stops at every station on its way (stop_min each), runs at its links' speeds by terrain, and a
trip waits half the headway, capped. Fares: fixed + per km of the straight line between the stations x
1.15 (the track is a little longer than the line).

Value a year: travellers' gain (the logsum, in dollars), wider benefits (cars and planes taken off,
agglomeration), and fares less operating cost; the ratio is Texas's: (gain + wider + any operating
surplus) x 50 years at 3% over capital plus any operating deficit x the same.
"""
import csv
import json
import math
import os

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from na.geo import km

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
            out[r["station_id"]] = {"name": r["name"], "country": r["country"], "pop": int(r["pop"]),
                                    "lat": float(r["lat"]), "lon": float(r["lon"]), "kind": r["kind"]}
    return out


def load_zones():
    with open(os.path.join(ROOT, "data", "zones", "zones.csv"), encoding="utf-8") as f:
        return [{"id": r["zone_id"], "name": r["name"], "country": r["country"], "station": r["station_id"],
                 "pop": int(r["pop"]), "at": (float(r["lat"]), float(r["lon"]))} for r in csv.DictReader(f)]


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


def demand(zones, p):
    """Every pair of zones min_km to max_km apart that both reach a station: a dict of numpy arrays (zone
    indexes a, b; km; car and air trips a day; work share; border minutes; country of each end), and the
    fitted gravity and air-share coefficients."""
    rows = us_pairs()
    grav = fit_gravity(zones, rows, p)
    air = fit_air_share(rows)
    work = sum(float(r["work_share"]) * float(r["trips_day"]) for r in rows) / sum(float(r["trips_day"]) for r in rows)
    zi = {z["id"]: i for i, z in enumerate(zones)}
    A, B, D, C, R, W = [], [], [], [], [], []
    for r in rows:
        if r["zone_a"] in zi and r["zone_b"] in zi and float(r["km"]) <= p["max_km"]:
            A.append(zi[r["zone_a"]]); B.append(zi[r["zone_b"]]); D.append(float(r["km"]))
            C.append(float(r["car_day"])); R.append(float(r["air_day"])); W.append(float(r["work_share"]))
    c0, ca, cg = grav[:3]
    fac = p["gravity"]["factor"]
    foreign = [i for i, z in enumerate(zones) if z["country"] != "US"]
    metro_us = [i for i, z in enumerate(zones) if z["country"] == "US" and "NonMSA" not in z["name"]]
    seen = set()
    for i in foreign:
        for j in foreign + metro_us:
            if i == j or (j, i) in seen:
                continue
            seen.add((i, j))
            zi_, zj = zones[i], zones[j]
            d = km(zi_["at"], zj["at"])
            if not p["min_km"] <= d <= p["max_km"]:
                continue
            t = fac[cpair(zi_["country"], zj["country"])] * math.exp(c0 + ca * math.log(zi_["pop"] * zj["pop"]) - cg * math.log(d))
            s = 1 / (1 + math.exp(-(air[0] + air[1] * math.log(d))))
            A.append(i); B.append(j); D.append(d); C.append(t * (1 - s)); R.append(t * s); W.append(work)
    A, B = np.array(A), np.array(B)
    ctry = np.array([z["country"] for z in zones])
    bmin = p["gravity"]["border_min"]
    border = np.array([bmin.get(cpair(x, y), 0) if x != y else 0 for x, y in zip(ctry[A], ctry[B])], dtype=float)
    vf = p["value_factor"]
    vfac = np.minimum(np.array([vf[c] for c in ctry[A]]), np.array([vf[c] for c in ctry[B]]))
    return {"a": A, "b": B, "km": np.array(D), "car": np.array(C), "air": np.array(R), "work": np.array(W),
            "border": border, "vfac": vfac}, {"gravity": grav, "air_share": air, "work_share": work}


# ---------------------------------------------------------------- costs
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
    return cost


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
                s = self.si[z["station"]]
                zs.append(s); zk.append(km(z["at"], tuple(pts[s])))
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
        tot = d["car"] + d["air"]
        self.s_car = np.clip(d["car"] / tot, 1e-3, 1.0)
        self.s_air = np.clip(1 - self.s_car, 0.0, 1.0)
        self.trips = {"work": tot * d["work"], "nonwork": tot * (1 - d["work"])}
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
            ivt = road / c["speed_kmh"] * 60 + d["border"]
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

    def evaluate(self, built, detail=False):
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
        for pu in ("work", "nonwork"):
            bc = self.bc[pu][ok]
            bt = p["cost_coef_per_dollar"][pu] * p["purposes"][pu]["vot_per_hour"] / 60
            vr = bt * (ivt[ok] + p["out_of_vehicle_weight"] * self.ovt[ok]) + bc * self.fare[ok]
            lo = np.minimum(vr - self.vcar[pu][ok] + self.asc[ok], 50)
            sc, sa_ = self.s_car[ok], self.s_air[ok]
            w_rail = np.log(sc) + lo
            t1 = np.exp(w_rail / scale)
            t2 = np.where(sa_ > 0, np.exp(np.log(np.maximum(sa_, 1e-12)) / scale), 0.0)
            inc = scale * np.log(t1 + t2)
            nest = np.exp(inc) / (sc + np.exp(inc))
            within = t1 / (t1 + t2)
            rail = nest * within
            car_new, air_new = 1 - nest, nest * (1 - within)
            trips = self.trips[pu][ok]
            gain = np.log(sc + np.exp(inc)) - np.log(sc + sa_)
            out["gain"] += float((trips * gain / np.abs(bc)).sum())
            rt = trips * rail
            rail_pairs[ok] += rt
            dk = self.dem["km"][ok]
            out["car_vkm"] += float((trips * (sc - car_new) * dk * p["benefits"]["car_circuity"] / p["benefits"]["car_occupancy"]).sum())
            out["air_pkm"] += float((trips * (sa_ - air_new) * dk).sum())
            out["air_trips"] += float((trips * (sa_ - air_new)).sum())
        rail_all = rail_pairs * (1 + h["induced_share"])
        out["rail"] = float(rail_all.sum())
        out["fares"] = float((rail_all * self.fare).sum())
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
        return float((2 * tpd * self.track[links] * 365 * cp["opex_per_train_km"]).sum() / 1e6
                     + self.track[links].sum() * cp["maintenance_per_km"])

    def stations_of(self, links):
        links = list(links)
        return set(self.la[links]) | set(self.lb[links]) if links else set()

    def capital_of(self, new, built, km_before=0.0):
        """$M to build links `new` on top of `built`: their track, and stations not yet built."""
        new = [i for i in new if i not in built]
        have = self.stations_of(built)
        stc = self.p["costs"]["station_musd"]
        sts = sum(stc[self.st[self.sid[s]]["kind"]] for s in self.stations_of(new) - have)
        return (float(self.capital[new].sum()) + sts) * learning(km_before, self.p)
