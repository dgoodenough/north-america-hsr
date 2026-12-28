"""Demand zones and candidate stations for the three countries.

    python tools/build_zones.py

US: the NextGen zones (metro areas split by state, and the rest of each state) are the demand zones;
every metro area (CBSA) of at least STATION_POP people gets one station, at its zones' people-weighted
centre. Canada and Mexico: metro areas of at least FOREIGN_POP people, each a zone and a station, placed at
the city's point in Natural Earth's populated places. People: the census metro area (2021, 2020) from
data/zones/metros_foreign.csv (Statistics Canada; Mexico's official Metrópolis de México 2020), or Natural
Earth's own figure for the smaller cities they don't list. Cities within MERGE_KM of a bigger one, or inside
its census metro area (INSIDE), belong to it, and a second metro area that close adds its people.

Each US metro zone also gets its metro area's yearly growth 2010-2019 (Census estimates,
data/raw/growth/cbsa-est2019-alldata.csv from www2.census.gov/programs-surveys/popest/datasets/2010-2019/metro/totals/),
which na/growth.py carries forward, fading.

Writes data/zones/zones.csv (zone_id, name, country, station_id, pop, lat, lon, trend) and
data/zones/stations.csv (station_id, name, country, state, pop, lat, lon, kind), and data/zones/places.csv
(Canadian and Mexican towns of 50,000 to 250,000 people: destinations for the demand model, no station).
"""
import csv
import io
import os
import sys
import zipfile
from collections import defaultdict

import shapefile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from na.geo import km  # noqa: E402

STATION_POP = 200_000     # US metro areas with a station
FOREIGN_POP = 250_000     # Canadian and Mexican cities with a station
MERGE_KM = 35
MAJOR_POP = 1_000_000     # a downtown terminal with an urban approach (na/model.link_capital)
SKIP_STATES = {"AK", "HI", "PR"}
RENAME = {"Montréal": "Montreal", "Québec": "Quebec City", "León": "Leon", "Ciudad Juárez": "Ciudad Juarez",
          "Torreón": "Torreon", "San Luis Potosí": "San Luis Potosi", "Mérida": "Merida", "Querétaro": "Queretaro",
          "Culiacán": "Culiacan", "Cancún": "Cancun", "Tuxtla Gutiérrez": "Tuxtla Gutierrez",
          "Trois-Rivières": "Trois-Rivieres", "Mazatlán": "Mazatlan", "Córdoba": "Cordoba"}

# metro areas whose NextGen zone carries a smaller city's name
CBSA_NAME = {"25540": "Hartford", "24340": "Grand Rapids", "49180": "Winston-Salem"}


def short(name):
    """'New York' for 'New York-Newark-Jersey City, NY-NJ-PA'."""
    return name.split(",")[0].split("-")[0].split("/")[0].strip()


def trends():
    """Each metro or micro area's yearly growth 2010-2019 (Census estimates), as a rate."""
    out = {}
    with open(os.path.join(ROOT, "data", "raw", "growth", "cbsa-est2019-alldata.csv"), encoding="latin-1") as f:
        for r in csv.DictReader(f):
            if r["LSAD"] in ("Metropolitan Statistical Area", "Micropolitan Statistical Area"):
                out[r["CBSA"]] = (int(r["POPESTIMATE2019"]) / int(r["POPESTIMATE2010"])) ** (1 / 9) - 1
    return out


def us():
    zones, by_cbsa = [], defaultdict(list)
    tr = trends()
    with open(os.path.join(ROOT, "data", "zones", "nextgen_zones.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if not r["lat"] or r["state"] in SKIP_STATES:
                continue
            z = {"zone_id": r["zone_id"], "name": r["name"], "country": "US", "pop": int(r["pop_2020"]),
                 "lat": float(r["lat"]), "lon": float(r["lon"]), "cbsa": r["cbsa"], "state": r["state"],
                 "trend": round(tr[r["cbsa"]], 5) if r["cbsa"] in tr and "NonMSA" not in r["name"] else ""}
            zones.append(z)
            if "NonMSA" not in r["name"]:
                by_cbsa[r["cbsa"]].append(z)
    stations = []
    for cbsa, zs in by_cbsa.items():
        pop = sum(z["pop"] for z in zs)
        if pop < STATION_POP:
            continue
        big = max(zs, key=lambda z: z["pop"])
        stations.append({"station_id": f"US{cbsa}", "name": CBSA_NAME.get(cbsa, short(big["name"])), "country": "US",
                         "state": big["state"], "pop": pop,
                         "lat": round(sum(z["lat"] * z["pop"] for z in zs) / pop, 4),
                         "lon": round(sum(z["lon"] * z["pop"] for z in zs) / pop, 4)})
    return zones, stations


INSIDE = {("Zumpango", "MX")}            # in Mexico City's metro area, but more than MERGE_KM from its centre
PHANTOM = {("Mazatlán", "Sonora")}       # Natural Earth puts a second Mazatlán of 500,000 in the desert
PLACE_POP = 50_000         # smaller Canadian and Mexican towns: destinations only (na/model.demand)


def places(cities):
    """Canadian and Mexican towns of PLACE_POP to FOREIGN_POP people (not within MERGE_KM of a station city):
    places a city's trips can go to, as the small US metros are for US cities."""
    z = zipfile.ZipFile(os.path.join(ROOT, "data", "raw", "ne_10m_populated_places.zip"))
    rd = shapefile.Reader(**{k: io.BytesIO(z.read(f"ne_10m_populated_places.{k}")) for k in ("shp", "dbf", "shx")})
    fields = [x[0] for x in rd.fields[1:]]
    out = []
    for rec in rd.records():
        r = dict(zip(fields, rec))
        if r["ADM0_A3"] not in ("CAN", "MEX") or not PLACE_POP <= r["POP_MAX"] < FOREIGN_POP:
            continue
        at = (r["LATITUDE"], r["LONGITUDE"])
        if any(km(at, (c["lat"], c["lon"])) < MERGE_KM for c in cities):
            continue
        out.append({"name": r["NAME"], "country": "CA" if r["ADM0_A3"] == "CAN" else "MX", "pop": int(r["POP_MAX"]),
                    "lat": round(at[0], 4), "lon": round(at[1], 4)})
    return out


def foreign():
    with open(os.path.join(ROOT, "data", "zones", "metros_foreign.csv"), encoding="utf-8") as f:
        census = {(r["name"], r["country"], r["state"]): int(r["pop"]) for r in csv.DictReader(f)}
    z = zipfile.ZipFile(os.path.join(ROOT, "data", "raw", "ne_10m_populated_places.zip"))
    rd = shapefile.Reader(**{k: io.BytesIO(z.read(f"ne_10m_populated_places.{k}")) for k in ("shp", "dbf", "shx")})
    fields = [x[0] for x in rd.fields[1:]]
    cities, found = [], set()
    for rec in rd.records():
        r = dict(zip(fields, rec))
        cc = {"CAN": "CA", "MEX": "MX"}.get(r["ADM0_A3"])
        if not cc or (r["NAME"], cc) in INSIDE or (r["NAME"], r["ADM1NAME"]) in PHANTOM:
            continue
        key = (r["NAME"], cc, r["ADM1NAME"])
        found.add(key)
        pop = census.get(key, int(r["POP_MAX"]))
        if pop >= FOREIGN_POP:
            cities.append((pop, key in census, r, cc))
    assert not set(census) - found, f"census metros with no Natural Earth point: {set(census) - found}"
    out = []
    for cc in ("CA", "MX"):
        kept = []
        for pop, counted, r, _ in sorted((c for c in cities if c[3] == cc), key=lambda c: -c[0]):
            at = (r["LATITUDE"], r["LONGITUDE"])
            home = next((k for k in kept if km(at, (k["lat"], k["lon"])) < MERGE_KM), None)
            if home:
                home["pop"] += pop if counted else 0    # a metro area of its own (Tlaxcala's, beside Puebla's)
                continue
            name = RENAME.get(r["NAME"], r["NAME"])
            kept.append({"zone_id": f"{cc}_{name.replace(' ', '_')}", "station_id": f"{cc}_{name.replace(' ', '_')}",
                         "name": name, "country": cc, "state": r["ADM1NAME"], "trend": "", "pop": pop,
                         "lat": round(at[0], 4), "lon": round(at[1], 4)})
        out += kept
    return out


def main():
    zones, stations = us()
    fr = foreign()
    stations += [dict(f) for f in fr]
    for s in stations:
        s["kind"] = "major" if s["pop"] >= MAJOR_POP else "minor"
    # each US zone's station: its own metro's, if it has one; else none (it reaches the nearest within the model's reach)
    sid = {s["station_id"] for s in stations}
    for z in zones:
        z["station_id"] = f"US{z['cbsa']}" if f"US{z['cbsa']}" in sid and "NonMSA" not in z["name"] else ""
    # a name two stations share gets its state (Portland, OR and Portland, ME)
    seen = defaultdict(list)
    for s in stations:
        seen[s["name"]].append(s)
    for name, ss in seen.items():
        if len(ss) > 1:
            for s in ss:
                if s["country"] == "US":
                    big = max((z for z in zones if z["cbsa"] == s["station_id"][2:]), key=lambda z: z["pop"])
                    s["name"] = f"{name}, {big['name'].split(', ')[-1].split('-')[0]}"
    zones += [dict(f) for f in fr]
    pl = places(fr)
    with open(os.path.join(ROOT, "data", "zones", "places.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["name", "country", "pop", "lat", "lon"])
        for x in sorted(pl, key=lambda x: -x["pop"]):
            w.writerow([x["name"], x["country"], x["pop"], x["lat"], x["lon"]])
    with open(os.path.join(ROOT, "data", "zones", "zones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["zone_id", "name", "country", "station_id", "pop", "lat", "lon", "trend"])
        for z in zones:
            w.writerow([z["zone_id"], z["name"], z["country"], z["station_id"], z["pop"], z["lat"], z["lon"], z["trend"]])
    with open(os.path.join(ROOT, "data", "zones", "stations.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["station_id", "name", "country", "state", "pop", "lat", "lon", "kind"])
        for s in sorted(stations, key=lambda s: -s["pop"]):
            w.writerow([s["station_id"], s["name"], s["country"], s["state"], s["pop"], s["lat"], s["lon"], s["kind"]])
    by = defaultdict(int)
    for s in stations:
        by[s["country"]] += 1
    print(f"{len(zones)} zones, {len(stations)} stations ({dict(by)}); "
          f"{sum(s['kind'] == 'major' for s in stations)} major")


if __name__ == "__main__":
    main()
