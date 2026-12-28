"""Today's long-distance travel between US zones: the FHWA / ORNL NextGen NHTS 2022 national
origin-destination data (annual person trips between NextGen zones: metro areas, split by state,
and the rest of each state), both directions added, per day.

    python tools/build_od.py

Only trips that were themselves 50 miles (80 km) or longer count: the survey gives each pair's trips by
length, and between neighbouring metros most are short ones across the line (70% of Los Angeles - Riverside's),
which no one makes by high-speed train.

Reads data/raw/od.zip (download it from https://nhts.ornl.gov/od/assets/data/2022_Passenger_OD_Annual.zip)
and data/zones/nextgen_zones.csv; writes data/flows/us_pairs.csv: every pair of zones in the lower 48
at least MIN_KM apart, with daily trips in total, by car, by air and by today's rail, and the work share.
"""
import csv
import io
import os
import sys
import zipfile
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from na.geo import km  # noqa: E402

MIN_KM = 80
LONG = ("50_75", "75_100", "100_150", "150_300", "gt300")   # the survey's trip-length bins, miles
SKIP_STATES = {"AK", "HI", "PR"}


def main():
    zones = {}
    with open(os.path.join(ROOT, "data", "zones", "nextgen_zones.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["lat"] and r["state"] not in SKIP_STATES:
                zones[r["zone_id"]] = (float(r["lat"]), float(r["lon"]))
    acc = defaultdict(lambda: [0.0] * 5)
    with zipfile.ZipFile(os.path.join(ROOT, "data", "raw", "od.zip")) as z:
        name = next(x for x in z.namelist() if x.lower().endswith(".csv"))
        with z.open(name) as src:
            for r in csv.DictReader(io.TextIOWrapper(src, encoding="utf-8")):
                a, b = r["origin_zone_id"], r["destination_zone_id"]
                if a == b or a not in zones or b not in zones:
                    continue
                d = acc[tuple(sorted((a, b)))]
                car, air, rail = (sum(float(r[f"{m}_{b}mi"] or 0) for b in LONG) for m in ("vehicle", "air", "rail"))
                n = car + air + rail
                work = float(r["purpose_work"] or 0) / max(float(r["annual_total_trips"] or 0), 1.0)   # of all the pair's trips
                for i, v in enumerate((n, car, air, rail, n * work)):
                    d[i] += v
    out = os.path.join(ROOT, "data", "flows", "us_pairs.csv")
    n = 0
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["zone_a", "zone_b", "km", "trips_day", "car_day", "air_day", "rail_day", "work_share"])
        for (a, b), d in sorted(acc.items()):
            dist = km(zones[a], zones[b])
            if dist < MIN_KM or d[0] <= 0:
                continue
            w.writerow([a, b, round(dist, 1), round(d[0] / 365, 2), round(d[1] / 365, 2), round(d[2] / 365, 2),
                        round(d[3] / 365, 2), round(d[4] / d[0], 4)])
            n += 1
    print(f"{out}: {n:,} zone pairs")


if __name__ == "__main__":
    main()
