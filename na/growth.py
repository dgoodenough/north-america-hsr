"""Population growth by zone, 2020 to 2100 (params.json growth).

A US metro zone grows at the national rate plus its metro area's 2010-2019 lead on the nation, fading
(e-folding over fade_years), scaled so the US adds up to its projection; the rest of each state, and every Canadian and Mexican city, grows with its
country. National paths are interpolated geometrically between the projection years given.
"""
import math

import numpy as np


def national(path, year):
    ys = sorted(int(y) for y in path)
    year = min(max(year, ys[0]), ys[-1])
    for a, b in zip(ys, ys[1:]):
        if a <= year <= b:
            pa, pb = path[str(a)], path[str(b)]
            return pa * (pb / pa) ** ((year - a) / (b - a))
    return path[str(ys[-1])]


def ramp(path, year):
    """A value rising in a straight line from nothing in path["from"] to path["add"] in path["to"], then steady
    (0 today, or with no path)."""
    if not path or year is None:
        return 0.0
    return path["add"] * min(1.0, max(0.0, (year - path["from"]) / (path["to"] - path["from"])))


def zone_factors(zones, p, year):
    """Each zone's people in `year` as a multiple of 2020's."""
    g = p["growth"]
    year = min(year, g["end"])
    t = max(0, year - 2020)
    fade = g["fade_years"]
    nat = {c: national(path, year) / national(path, 2020) for c, path in g["national_m"].items()}
    out = np.empty(len(zones))
    for i, z in enumerate(zones):
        f = nat[z["country"]]
        if z.get("trend") is not None:
            lead = math.log(1 + z["trend"]) - math.log(1 + g["us_trend_2010_2019"])
            f *= math.exp(lead * fade * (1 - math.exp(-t / fade)))
        out[i] = f
    # the metros' leads don't quite cancel out: scale the US zones to add up to the national projection
    us = np.array([z["country"] == "US" for z in zones])
    pop = np.array([z["pop"] for z in zones], dtype=float)
    out[us] *= nat["US"] * pop[us].sum() / (pop[us] * out[us]).sum()
    return out
