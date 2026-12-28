"""Fit rail's constant against the car on corridors that have trains today, outside Boston - Washington.

    python study/calibrate.py

For each corridor in data/flows/rail_corridors.csv (approximate timetable minutes; the riders are the survey's,
or rail_today.csv's for Brightline), the model predicts today's riders from today's train time, with a wait of
max_wait_min. The constant (at asc_ref_km and beyond) and its fall per log of distance below that are the pair
that miss least, in the root mean square of ln(predicted / observed), every corridor counting the same. Corridors
are then left out one at a time for a range. Boston - Washington is not used: the model builds on its riders
directly. Writes study/calibrate.md; put the fitted values in na/params.json (hsr.asc_vs_car, asc_per_ln_km).
"""
import csv
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from na.model import Model  # noqa: E402

M = Model()
p, h, d = M.p, M.p["hsr"], M.dem
metro = np.array([z["id"].split("_")[0] for z in M.zones])
A, B = metro[d["a"]], metro[d["b"]]
OVT = h["access_min"] + h["egress_min"] + h["terminal_min"] + h["max_wait_min"]
SCALE = p["nest_public_scale"]


def predict(k, minutes, const, slope):
    """Riders a day on pairs k by a train of `minutes`, from a base without today's train."""
    asc = const - slope * np.log(h["asc_ref_km"] / np.minimum(d["km"][k], h["asc_ref_km"]))
    riders = 0.0
    for pu in ("work", "nonwork"):
        bc = p["cost_coef_per_dollar"][pu]
        v = bc * p["purposes"][pu]["vot_per_hour"] / 60 * (minutes + p["out_of_vehicle_weight"] * OVT) + bc * M.fare[k]
        base = 1 - M.s_old[k]
        car, pub = M.s_car[k] / base, np.maximum(M.s_pub[k] / base, 1e-12)
        t1 = np.exp((np.log(car) + v - M.vcar[pu][k] + asc) / SCALE)
        t2 = pub ** (1 / SCALE)
        nest = (t1 + t2) ** SCALE
        riders += (M.trips0[pu][k] * nest / (car + nest) * t1 / (t1 + t2)).sum()
    return riders


rows = []
with open(os.path.join(ROOT, "data", "flows", "rail_corridors.csv"), encoding="utf-8") as f:
    for r in csv.DictReader(f):
        k = np.nonzero(((A == r["metro_a"]) & (B == r["metro_b"])) | ((A == r["metro_b"]) & (B == r["metro_a"])))[0]
        w = (M.trips0["work"] + M.trips0["nonwork"])[k]
        rows.append((r["name"], k, float(r["minutes"]), d["rail0"][k].sum(), np.average(d["km"][k], weights=w)))
CONST, SLOPE = np.round(np.arange(-2, 3.01, 0.05), 2), np.round(np.arange(0, 7.01, 0.1), 2)
E = np.array([[[np.log(max(predict(k, m, c, s), 0.01) / o) for _, k, m, o, _ in rows] for s in SLOPE] for c in CONST])


def fit(use):
    i, j = np.unravel_index((E[:, :, use] ** 2).mean(axis=2).argmin(), E.shape[:2])
    return CONST[i], SLOPE[j]


every = list(range(len(rows)))
const, slope = fit(every)
loo = [fit([i for i in every if i != j]) for j in every]
at = {(c, s): E[np.abs(CONST - c).argmin(), np.abs(SLOPE - s).argmin()] for c, s in ((const, slope), (0.45, 4.4), (0.45, 2.5))}
miss = {k: (np.exp(v.mean()), np.exp(np.sqrt((v ** 2).mean()))) for k, v in at.items()}
se = float(np.sqrt((at[const, slope] ** 2).sum() / (len(rows) - 2) / len(rows)))
L = ["# Rail's constant, fitted on trains running today", "", "Written by `study/calibrate.py`. Access 25 and 20 minutes, "
     "US fares, a 30-minute wait. Riders observed are the 2022 survey's (thin on small corridors), and Brightline's 2024.", "",
     f"**Constant {const:+.2f} at 300 km and beyond, falling {slope:.1f} per log of distance below it.** "
     f"Typical miss {miss[const, slope][1]:.1f} times. Leaving out one corridor at a time, the constant runs from "
     f"{min(c for c, _ in loo):+.2f} to {max(c for c, _ in loo):+.2f} and the slope from {min(s for _, s in loo):.1f} to {max(s for _, s in loo):.1f}. "
     f"The sensitivities move the constant by two standard errors: {2 * se:.2f} either way.", "",
     "| Setting | Average predicted / actual | Typical miss |", "|---|---|---|",
     f"| Fitted | {miss[const, slope][0]:.2f} | {miss[const, slope][1]:.1f}x |",
     f"| Texas Transit's (0.46, 4.4) | {miss[0.45, 4.4][0]:.2f} | {miss[0.45, 4.4][1]:.1f}x |",
     f"| This study's first (0.46, 2.55) | {miss[0.45, 2.5][0]:.2f} | {miss[0.45, 2.5][1]:.1f}x |", "",
     "| Corridor | km | Train today, minutes | Riders a day | Predicted |", "|---|---|---|---|---|"]
for n, k, m, o, dist in rows:
    L.append(f"| {n} | {dist:.0f} | {m:.0f} | {o:,.0f} | {predict(k, m, const, slope):,.0f} |")
with open(os.path.join(ROOT, "study", "calibrate.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(L) + "\n")
print("\n".join(L))
