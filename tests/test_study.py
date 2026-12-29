"""Checks that the model means what it says, and that what's published matches it.

    python -m unittest discover tests        # about 15 seconds; needs only the files in git
"""
import copy
import csv
import json
import os
import re
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from na import growth, plan  # noqa: E402
from na.geo import along, km  # noqa: E402
from na.model import Model  # noqa: E402
from na.terrain import _in_ring  # noqa: E402
from tools import compare_world  # noqa: E402
from tools.build_all_aboard import MARITIMES, PROVINCES, STATES, WYOMING  # noqa: E402
from tools.build_plan import rosy  # noqa: E402

M, BIG = Model(), Model(p=rosy())
NAME = {M.st[s]["name"]: i for i, s in enumerate(M.sid)}


def route(*cities):
    """The links of the fastest way through these cities."""
    _, P = M.times(range(len(M.links)), paths=True)
    out = set()
    for a, b in zip(cities, cities[1:]):
        a, b = NAME[a], NAME[b]
        while b != a:
            q = P[a, b]
            out.add(next(i for i in range(len(M.links)) if {M.la[i], M.lb[i]} == {q, b}))
            b = q
    return out


class Demand(unittest.TestCase):
    def test_growth_keeps_trips_per_person_steady(self):
        a, b, t, _ = M._all
        pop = np.array([z["pop"] for z in M.zones], dtype=float)
        for year in (2050, 2100):
            f = growth.zone_factors(M.zones, M.p, year)
            people = (pop * f).sum() / pop.sum()
            trips = sum(M.trips_at(year).values()).sum() / sum(M.trips0.values()).sum()
            self.assertAlmostEqual(trips / people, 1, delta=0.05)

    def test_us_zones_add_up_to_the_national_projection(self):
        us = [z for z in M.zones if z["country"] == "US"]
        pop = np.array([z["pop"] for z in us], dtype=float)
        path = M.p["growth"]["national_m"]["US"]
        for year in (2040, 2100):
            grown = (pop * growth.zone_factors(us, M.p, year)).sum() / pop.sum()
            self.assertAlmostEqual(grown, path[str(year)] / path["2020"], places=6)

    def test_canadians_cross_the_border_as_often_as_they_say(self):
        c = np.array([z["country"] for z in M.zones])
        from na.model import foreign_trips
        trips, _ = foreign_trips(M.zones, M.p, M.fits["destinations"])
        to_us = sum(t / 2 for (i, j), (_, t) in trips.items() if {c[i], c[j]} == {"CA", "US"})
        home = sum(t for (i, j), (_, t) in trips.items() if c[i] == c[j] == "CA")
        self.assertLess(to_us / (to_us + home), 0.15)   # 9% counting trips to towns without a station

    def test_neighbouring_suburbs_are_not_intercity(self):
        k = [k for k in range(len(M.sa)) if {M.sa[k], M.sb[k]} == {NAME["Los Angeles"], NAME["Riverside"]}]
        self.assertLess(sum(M.trips0["work"][k] + M.trips0["nonwork"][k]), 600_000)    # 1.66M with the short ones


class GoBig(unittest.TestCase):
    def test_the_brighter_outlook_is_the_one_described(self):
        self.assertNotIn("rosy", BIG.p)
        grow = BIG.p["hsr"]["appeal_growth"]
        self.assertEqual([growth.ramp(grow, y) for y in (None, 2030)], [0, 0])
        self.assertAlmostEqual(growth.ramp(grow, 2060), M.p["hsr"]["asc_error"])   # as params.json says
        self.assertAlmostEqual(growth.ramp(BIG.p["growth"]["trips_a_person"], 2150), 0.25)
        self.assertLess(BIG.capital.sum(), M.capital.sum())

    def test_habit_fills_todays_trains_too(self):
        """A new line on a corridor with trains today is credited with what it adds, not with the habit itself."""
        L = route("Boston", "New York", "Washington")
        same = copy.deepcopy(BIG.p)
        same["hsr"].pop("appeal_growth")
        a, b = BIG.evaluate(L, year=2100)["gain"], Model(p=same).evaluate(L, year=2100)["gain"]
        self.assertGreater(a, b)
        self.assertLess(a, 2 * b)


class Lines(unittest.TestCase):
    def test_new_trains_keep_todays_riders(self):
        ev = M.evaluate(route("Boston", "New York", "Washington"), detail=True)
        k = ev["ok"] & (M.trust == 1)
        self.assertGreater(ev["pair_rail"][k].sum(), M.dem["rail0"][k].sum())

    def test_every_rider_is_on_every_link_of_the_way(self):
        L = route("Boston", "New York", "Washington")
        ev = M.evaluate(L, detail=True)
        _, P = M.times(L, paths=True)
        by_hand = 0.0
        for k in np.nonzero(ev["pair_rail"])[0]:
            b = M.sb[k]
            while b != M.sa[k]:
                by_hand += ev["pair_rail"][k]
                b = P[M.sa[k], b]
        self.assertAlmostEqual(ev["load"].sum() / by_hand, 1, places=6)

    def test_running_costs_seat_the_riders(self):
        n, double, _ = M.trains(np.array([0.0, 20_000.0, 200_000.0]))
        cp = M.p["costs"]
        seats = 2 * n * cp["seats"] * (1 + double) * cp["load_factor"]
        self.assertTrue((seats >= [0, 20_000 - 1e-6, 200_000 - 1e-6]).all())
        self.assertEqual(n[0], cp["service_hours"])

    def test_south_florida_goes_round_the_everglades(self):
        """No link has more than 2 km in protected land, stations' own surroundings aside."""
        with open(os.path.join(ROOT, "data", "network", "florida_protected.json"), encoding="utf-8") as f:
            units = json.load(f)
        self.assertTrue({"Everglades National Park", "Big Cypress National Preserve"} <= {u["name"] for u in units})
        rings = [[np.array(r) for r in p] for u in units for p in u["polygons"]]
        cities = {M.sid[NAME[c]] for c in ("Miami", "Naples", "Cape Coral", "Port St. Lucie")}
        south = [l for l in M.links if {l["a"], l["b"]} & cities]
        self.assertGreater(len(south), 3)
        for l in south:
            pts = [(M.st[l["a"]]["lat"], M.st[l["a"]]["lon"]), *map(tuple, l["via"]), (M.st[l["b"]]["lat"], M.st[l["b"]]["lon"])]
            inside = 0.0
            for p, q in zip(pts, pts[1:]):
                n = max(2, int(km(p, q) * 2))
                for i in range(n):
                    lat, lon = along(p, q, i / n)
                    inside += any(sum(_in_ring(lon, lat, r) for r in poly) % 2 for poly in rings) * km(p, q) / n
            self.assertLessEqual(inside, 2, (M.st[l["a"]]["name"], M.st[l["b"]]["name"]))

    def test_every_city_can_be_reached(self):
        for a, b in (("Salt Lake City", "Denver"), ("Laredo", "San Antonio"), ("New York", "Los Angeles")):
            self.assertTrue(route(a, b))


class Published(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "docs", "data", "plan.json"), encoding="utf-8") as f:
            cls.D = json.load(f)
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            cls.readme = f.read()
        cls.hubs = {M.st[M.sid[h[0]]]["name"]: h for h in plan.hubs_of(M)}

    def test_turns_are_spent_near_the_city(self):
        for key, p in self.D["plans"].items():
            for q in p["projects"]:
                if q["hub"] in self.hubs:
                    ends = set(M.la[q["links"]]) | set(M.lb[q["links"]])
                    near = min(M.st_km[i, s] for i in self.hubs[q["hub"]] for s in ends)
                    self.assertLessEqual(near, M.p["plan"]["hub_reach_km"], (key, q["name"], q["hub"]))

    def test_small_cities_join_through_their_own_state(self):
        paths = {m: set().union(*(c for c in plan.candidates(m) if len(c) > 1)) for m in (M, BIG)}   # a big-city corridor may cross
        for key, p in self.D["plans"].items():
            big_paths = paths[M if key == "main" else BIG]
            for q in p["projects"]:
                if q["hub"] == "all aboard":        # there to reach the states, whatever the rule
                    continue
                if len(q["links"]) == 1 and q["links"][0] not in big_paths:
                    a, b = (M.st[M.links[q["links"][0]][e]] for e in ("a", "b"))
                    self.assertTrue("major" in (a["kind"], b["kind"]) or (a["country"], a["state"]) == (b["country"], b["state"]), q["name"])

    def test_no_year_spends_more_than_the_budget(self):
        rate, _ = plan.per_resident_budget(M)
        for key, share in (("main", .5), ("big", 1), ("aboard", 1)):
            left = plan.allowance(M, rate * share)
            for q in self.D["plans"][key]["projects"]:
                for y in range(q["start"], q["open"]):
                    left[y] -= q["capital"] * 1000 / (q["open"] - q["start"])
            self.assertGreaterEqual(min(left.values()), -100)    # rounding

    def test_all_aboard_is_go_big_and_every_state(self):
        big, aboard = self.D["plans"]["big"], self.D["plans"]["aboard"]
        key = lambda q: (q["name"], q["start"], q["open"], q["capital"])  # noqa: E731
        self.assertEqual([key(q) for q in big["projects"]], [key(q) for q in aboard["projects"] if q["hub"] != "all aboard"])
        st = {s["id"]: s for s in self.D["stations"]}
        self.assertEqual({st[s]["state"] for s in aboard["first"] if st[s]["country"] == "US"}, set(STATES))
        self.assertEqual({st[s]["state"] for s in aboard["first"] if st[s]["country"] == "CA"},
                         {p for p, n in PROVINCES.items() if n >= WYOMING and p not in MARITIMES})
        for city in ("Denver", "Salt Lake City", "Omaha", "Albuquerque", "Winnipeg", "Boise City", "Huntington", "Saskatoon", "Sioux Falls", "Billings", "Cheyenne"):
            self.assertIn(next(s["id"] for s in self.D["stations"] if s["name"] == city), aboard["first"], city)
        # each added line opens onto a network already running, and each added stop is on its line
        links = {l["i"]: l for l in self.D["links"]}
        for q in aboard["projects"]:
            if q["hub"] == "all aboard":
                ends = {links[i][e] for i in q["links"] for e in "ab"}
                self.assertTrue(any(r["open"] <= q["open"] and i not in {str(x) for x in q["links"]} and {links[int(i)]["a"], links[int(i)]["b"]} & ends
                                    for i, r in aboard["links"].items()), q["name"])
        for x in aboard["stops"]:
            path, at = links[x["link"]]["path"], (st[x["id"]]["lat"], st[x["id"]]["lon"])
            self.assertLessEqual(min(km(along(p, q, i / 200), at) for p, q in zip(path, path[1:]) for i in range(201)), 15, x["id"])

    def test_the_readme_quotes_the_plan(self):
        s = self.D["plans"]["main"]["summary"]
        for number in (f"{s['projects']} lines", f"{s['km']:,} km", f"{s['stations']} stations", f"${s['capital'] / 1000:.2f} trillion",
                       f"${s['return']:.2f}", f"{s['km_in_every_version']:,} km"):
            self.assertIn(number, self.readme)
        for k, p in self.D["plans"].items():
            x = p["summary"]
            name = {"main": "Main Plan", "big": "Go Big", "aboard": "All Aboard"}[k]
            row = re.search(rf"\| \**{name}, \${self.D['meta']['budgets'][k]:.0f}B[^\n]*", self.readme)
            self.assertTrue(row, k)
            for number in (x["projects"], f"{x['km']:,}", x["done"], f"${x['return']:.2f}"):
                self.assertIn(str(number), row[0], k)


class World(unittest.TestCase):
    """The comparison with lines built elsewhere."""
    @classmethod
    def setUpClass(cls):
        cls.lines = [r for r in compare_world.world_lines() if r["line"]]
        with open(os.path.join(ROOT, "docs", "data", "world.json"), encoding="utf-8") as f:
            cls.W = json.load(f)

    def test_only_fast_lines_open_today_count(self):
        for r in self.lines:
            self.assertGreaterEqual(int(r["speed"]), 250, r["line"])
            self.assertLessEqual(int(r["opened"]), 2026, r["line"])
        self.assertEqual({r["region"] for r in self.lines}, set(compare_world.PLACES[1:]) | set(compare_world.EUROPE))
        self.assertEqual(sum(len(n["lines"]) for n in self.W["theirs"].values()), len(self.lines))

    def test_cities_are_where_their_lines_say(self):
        with open(os.path.join(ROOT, "data", "world", "cities.csv"), encoding="utf-8") as f:
            at = {r["city"]: (float(r["lat"]), float(r["lon"])) for r in csv.DictReader(f)}
        for r in self.lines:       # a namesake in the wrong province would make the route far longer than the line
            crow = sum(km(at[a], at[b]) for c in r["chains"] for a, b in zip(c, c[1:]))
            self.assertLess(crow, float(r["km"]) * 1.45 + 60, r["line"])
            self.assertGreater(crow, float(r["km"]) * 0.55, r["line"])

    def test_the_score(self):
        pop, home = {"a": 2e6, "b": 1e6, "c": 1e6}, {"a": 1, "b": 1, "c": 2}
        one = compare_world.busy([("a", "b", 200, 1)], pop, home)[0]
        self.assertAlmostEqual(one, 2 ** compare_world.POWER / 200 ** compare_world.DISTANCE)
        both = compare_world.busy([("a", "b", 200, 1), ("b", "c", 200, 1)], pop, home)
        self.assertGreater(both[0], one)       # trips to c use it too
        self.assertAlmostEqual(compare_world.busy([("a", "c", 200, 1)], pop, home)[0], one * compare_world.CROSS_BORDER)
        self.assertEqual(compare_world.busy([("a", "b", 2000, 9)], pop, home)[0], 0)      # too far for a day

    def test_published_files_match_the_tool_and_the_readme(self):
        self.assertEqual(json.loads(json.dumps(compare_world.published()[0])), self.W)
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        for n in [*self.W["ours"].values(), *self.W["theirs"].values()]:
            self.assertIn(f"| {n['name']} | {len(n['lines'])} | {n['km']:,} | {n['middle']:,.0f} |", readme)
        for r in self.W["left_out"]:      # the page says why the plan leaves them out
            self.assertLess(r["return"], M.p["budget"]["floor_ratio"], r["name"])
        europe = self.W["theirs"]["Europe"]
        for n in self.W["ours"].values():
            self.assertIn(f"{100 * compare_world.share_above(n, europe['middle']):.0f}%", readme)


if __name__ == "__main__":
    unittest.main()
