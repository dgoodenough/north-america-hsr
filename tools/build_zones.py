"""Demand zones and candidate stations for the three countries.

    python tools/build_zones.py

US: the NextGen zones (metro areas split by state, and the rest of each state) are the demand zones;
every metro area (CBSA) of at least STATION_POP people gets one station, at its zones' people-weighted
centre. Canada and Mexico: cities from Natural Earth's populated places (POP_MAX, its urban-area
population, about 2015-2020) of at least FOREIGN_POP people, each a zone and a station; cities within
MERGE_KM of a bigger one are folded into it (Nezahualcóyotl into Mexico City).

Writes data/zones/zones.csv (zone_id, name, country, station_id, pop, lat, lon) and
data/zones/stations.csv (station_id, name, country, pop, lat, lon, kind).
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
MAJOR_POP = 1_000_000     # a downtown terminal with an urban approach (na/costs.py)
SKIP_STATES = {"AK", "HI", "PR"}
RENAME = {"Montréal": "Montreal", "Québec": "Quebec City", "León": "Leon", "Ciudad Juárez": "Ciudad Juarez",
          "Torreón": "Torreon", "San Luis Potosí": "San Luis Potosi", "Mérida": "Merida", "Querétaro": "Queretaro",
          "Culiacán": "Culiacan", "Cancún": "Cancun", "Tuxtla Gutiérrez": "Tuxtla Gutierrez",
          "Trois-Rivières": "Trois-Rivieres", "Mazatlán": "Mazatlan"}

# metro areas whose NextGen zone carries a smaller city's name
CBSA_NAME = {"25540": "Hartford", "24340": "Grand Rapids", "49180": "Winston-Salem"}


def short(name):
    """'New York' for 'New York-Newark-Jersey City, NY-NJ-PA'."""
    return name.split(",")[0].split("-")[0].split("/")[0].strip()


def us():
    zones, by_cbsa = [], defaultdict(list)
    with open(os.path.join(ROOT, "data", "zones", "nextgen_zones.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if not r["lat"] or r["state"] in SKIP_STATES:
                continue
            z = {"zone_id": r["zone_id"], "name": r["name"], "country": "US", "pop": int(r["pop_2020"]),
                 "lat": float(r["lat"]), "lon": float(r["lon"]), "cbsa": r["cbsa"]}
            zones.append(z)
            if "NonMSA" not in r["name"]:
                by_cbsa[r["cbsa"]].append(z)
    stations = []
    for cbsa, zs in by_cbsa.items():
        pop = sum(z["pop"] for z in zs)
        if pop < STATION_POP:
            continue
        big = max(zs, key=lambda z: z["pop"])
        stations.append({"station_id": f"US{cbsa}", "name": CBSA_NAME.get(cbsa, short(big["name"])), "country": "US", "pop": pop,
                         "lat": round(sum(z["lat"] * z["pop"] for z in zs) / pop, 4),
                         "lon": round(sum(z["lon"] * z["pop"] for z in zs) / pop, 4)})
    return zones, stations


def foreign():
    z = zipfile.ZipFile(os.path.join(ROOT, "data", "raw", "ne_10m_populated_places.zip"))
    rd = shapefile.Reader(**{k: io.BytesIO(z.read(f"ne_10m_populated_places.{k}")) for k in ("shp", "dbf", "shx")})
    fields = [x[0] for x in rd.fields[1:]]
    rows = [dict(zip(fields, rec)) for rec in rd.records()]
    out = []
    for c, cc in (("CAN", "CA"), ("MEX", "MX")):
        cities = sorted((r for r in rows if r["ADM0_A3"] == c and r["POP_MAX"] >= FOREIGN_POP), key=lambda r: -r["POP_MAX"])
        kept = []
        for r in cities:
            at = (r["LATITUDE"], r["LONGITUDE"])
            if any(r["NAME"] == k["src"] for k in kept):
                continue
            near = next((k for k in kept if km(at, (k["lat"], k["lon"])) < MERGE_KM), None)
            if near:
                near["pop"] += r["POP_MAX"]
                continue
            name = RENAME.get(r["NAME"], r["NAME"])
            kept.append({"zone_id": f"{cc}_{name.replace(' ', '_')}", "station_id": f"{cc}_{name.replace(' ', '_')}",
                         "name": name, "country": cc, "pop": int(r["POP_MAX"]), "lat": round(at[0], 4),
                         "lon": round(at[1], 4), "src": r["NAME"]})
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
    with open(os.path.join(ROOT, "data", "zones", "zones.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["zone_id", "name", "country", "station_id", "pop", "lat", "lon"])
        for z in zones:
            w.writerow([z["zone_id"], z["name"], z["country"], z["station_id"], z["pop"], z["lat"], z["lon"]])
    with open(os.path.join(ROOT, "data", "zones", "stations.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["station_id", "name", "country", "pop", "lat", "lon", "kind"])
        for s in sorted(stations, key=lambda s: -s["pop"]):
            w.writerow([s["station_id"], s["name"], s["country"], s["pop"], s["lat"], s["lon"], s["kind"]])
    by = defaultdict(int)
    for s in stations:
        by[s["country"]] += 1
    print(f"{len(zones)} zones, {len(stations)} stations ({dict(by)}); "
          f"{sum(s['kind'] == 'major' for s in stations)} major")


if __name__ == "__main__":
    main()
