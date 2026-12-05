# North America High-Speed Rail

A high-speed rail plan for the United States, Canada and Mexico, built from the intercity model of
[Texas Transit](https://github.com/dgoodenough/texas-transit). Each step builds whichever line gives the
best value for its cost, given everything built before it. Construction is paid for from a yearly budget
and runs to 2100.

**Map:** [dgoodenough.github.io/north-america-hsr](https://dgoodenough.github.io/north-america-hsr/) (GitHub Pages, from `docs/`). It has a year slider,
four budgets, a trip lookup, and every project in the order it is built.
**Tables:** [`study/results.md`](study/results.md).

## What it finds

At Texas Transit's high-speed spending rate per person, applied to the whole continent ($95.8B a year):

- **106 projects, 24,950 km, 162 stations, $2.44 trillion** at high costs. The last line opens in 2059.
- **328 million riders a year** at today's travel volumes, with 71M fewer air trips and 64.5B fewer car-km a year.
- **Florida, the Texas Triangle and the Northeast come first.**
  - Orlando–Miami, Tampa–Orlando, San Antonio–Houston–Dallas and Atlanta–Orlando are under way in 2027.
  - Washington–Boston and Atlanta–Washington follow. Most of these open in the mid-2030s.
- **The Carolinas, Virginia and Tennessee are building by the mid-2030s too.**
- **California, Las Vegas and Arizona follow in the 2040s:**
  - San Diego–Los Angeles–Sacramento and San Francisco;
  - Los Angeles–Las Vegas;
  - Las Vegas–Phoenix–Tucson by way of Lake Havasu.
- **The Midwest and the Gulf Coast come in the 2050s:** Chicago's lines, Detroit, Ohio and Mobile–Pensacola.
- **Canada is reached through the Northeast:**
  - New York–Montreal and Toronto–Buffalo–Albany–Hartford both open in 2044.
  - Detroit–London–Toronto follows in 2051.
  - Toronto–Montreal itself opens in 2053.
- **The Pacific Northwest, the Mountain West, the Plains and Mexico get nothing above the floor ratio (0.25).**
  The reasons are under "Mexico" below.
- **The finished network's benefit-cost ratio is 0.35.** That counts the busy links' extra trains and a
  small running deficit. The best single projects return more than their cost (Orlando–Miami 1.24,
  San Antonio–Dallas 1.14). The tail, built down to the floor of 0.25, pulls the total down.

Other budgets:

| Budget a year | Network finished | km open in 2040 | 2050 | 2075 |
|---|---|---|---|---|
| $24B (a quarter) | 58 of 106 projects by 2100 | 2,009 | 3,907 | 9,426 |
| $48B (half) | 2086 | 3,604 | 8,155 | 20,122 |
| **$96B (Texas rate)** | **2059** | **7,847** | **17,033** | **24,950** |
| $192B (double) | 2044 | 16,828 | 24,950 | 24,950 |

**Sensitivity: central costs, with a continental delivery office learning as it builds.** The plan
grows to 132 projects and 30,322 km for $1.76T, finished by 2051. The extra lines include
Los Angeles–Phoenix via Lake Havasu, Dallas–Memphis and the California coast.

## How it works

```
python tools/build_od.py      # today's US travel between NextGen zones  -> data/flows/us_pairs.csv
python tools/build_zones.py   # zones and stations, three countries      -> data/zones/{zones,stations}.csv
python tools/build_links.py   # candidate links and their terrain        -> data/network/links.json
python tools/build_plan.py    # the plan, budgets, loads, sensitivity    -> docs/data/plan.json, study/results.md
```

Every assumption is in [`na/params.json`](na/params.json), next to its source or the word *assumption*.

### Travel demand

- **US:** the FHWA/ORNL **NextGen NHTS 2022** national origin-destination data.
  - It gives annual person trips by car, air and rail between metro areas (split by state) and the rest of each state.
  - Both directions are added together and the totals are converted to trips per day.
  - Only pairs 80 to 2,000 km apart in the lower 48 are used.
- **Canada and Mexico:** cities of 250,000 or more, from Natural Earth's populated places.
  - Their trips come from a **gravity model** fitted on US metro pairs 150–1,500 km apart:
    trips = e^c · (pop_a·pop_b)^0.93 / km^1.67.
  - The fit is trip-weighted (R² 0.77), and its constant is set so the fitted pairs add up to today's trips.
- **Country factors** (assumptions):

  | Pair | Factor |
  |---|---|
  | Within Canada | 1 |
  | Within Mexico | 0.5 |
  | Across the Canadian border | 0.4 |
  | Across the Mexican border | 0.3 |
  | Canada–Mexico | 0.2 |

- **Car and air split** on gravity pairs: a logit on distance fitted to the US data.
- **Leftovers:** the rest-of-state zones (rural and small-town America) are left out of rail demand,
  since they have no single place to put a station. Today's rail riders are left out as well.

### Mode choice

This is Texas Transit's pivot-point nested logit, calibrated there to Brightline's Miami–Orlando riders.

- **Nest:** air and rail share a nest (scale 0.6).
- **Short trips:** rail's constant falls below 300 km.
- **Fares:** $15 + $0.20/km.
- **Out-of-vehicle time:** trains every 30 minutes, plus access and terminal time.
- **Induced trips:** 10% extra.
- **Benefits:** travellers' gain is the change in logsum, in dollars. On top of that:
  - 11¢ for each car-km taken off the road;
  - 3¢ for each air passenger-km;
  - 10% of the travellers' gain for agglomeration.
- **Two additions for a continent:**
  - **Rides over five hours are left to car and air.** The model was calibrated on 300 km trips. Over
    1,500 km its time coefficients would move nearly every driver onto an eight-hour train. Five hours
    is about where high-speed rail stops holding a large share in Europe and China.
  - **On any trip with a Mexican end, money weighs 2.5 times as much** (value factor 0.4), because
    incomes are lower.

### Terrain and cost (the "not too crazy" part)

- **Candidate links:** any two stations up to 650 km apart, unless a third station lies nearly on the
  way (going through it adds 10% or less). That gives 851 links.
- **Terrain sampling:** each link is cut into 5 km segments.
  - Each segment is sampled on its centreline and 2.5 km to each side, using AWS Terrain Tiles
    (zoom 8, about 500 m pixels).
  - Each segment is classed by the difference between its highest and lowest point:

| Class | Rule | Cost $M/km (low / central / **high**) | Track km per straight km | Average speed |
|---|---|---|---|---|
| flat | relief under 60 m | 32 / 50 / **62** | 1.04 | 260 km/h |
| rolling | 60–250 m | 50 / 75 / **95** | 1.08 | 240 km/h |
| mountain | 250 m or more | 110 / 160 / **220** | 1.20 | 180 km/h |
| water | open sea or a large lake | 200 / 280 / **350** | 1.00 | 200 km/h |

- **Water crossings:** up to 3 km of water is bridged.
  - A longer crossing tries one detour point to the side, chosen by cost-weighted length.
  - If no detour works, the link is dropped. 60 links detour, and 45 are dropped (most of them across
    the Great Lakes, Lake Michigan, Chesapeake Bay, Lake Pontchartrain or Puget Sound).
- **Approaches and stations:**
  - Cities of a million or more get 12 km of urban approach ($150–300M/km) plus 10 km of town approach,
    and a $600M station.
  - Smaller cities get shorter approaches and a $150M station.
- **Flat, rolling, urban and town rates** are Texas Transit's, from Brightline West, Texas Central and
  California's Central Valley. Mountain and water rates are assumptions, in line with California's
  mountain crossings and Europe's mountain lines.
- **Main case:** high rates and no learning, as in Texas's own best-ratio schedule.

### The plan and the budget

- **Candidates:** every single link, plus, for every pair of million-plus cities up to 900 km apart,
  the fastest path between them as one project (1,302 candidates in all).
- **Search, one round at a time:**
  1. Value every candidate on top of what is already chosen: its gain plus any operating surplus,
     over its capital plus any operating deficit, for 50 years at 3%.
  2. Take the best.
  3. Stop when the best is under 0.25.
- **Budget:** Texas Transit's best-ratio plan spends $429B on high-speed rail over 2025–2100 for
  29.1M Texans, which is $194 a person a year. Across 494M North Americans that is $95.8B a year.
  - A project takes 6 years plus half a year per 100 km, at most 10.
  - It spends evenly over those years and starts as soon as the year's money allows, never before
    the project ahead of it.
- **Trains:** the finished network's loads, from each pair's fastest path, set the trains on each link.
  - Every 120, 60 or 30 minutes with 400-seat trains.
  - Busier than that, double-length trains, as often as every 3 minutes, at 1.6 times the cost per km.
  - Running costs are Texas's: $40 a train-km and $0.25M a track km a year.

## Caveats

- **Today's travel, no growth.** Both the riders and the benefits are at 2022 travel volumes. Growth
  to 2100 would raise every line, and the later lines most of all.
- **Mexico.** Nothing in Mexico reaches the floor. Three assumptions drive that:
  - Mexican trips are half the gravity model's US rate.
  - Mexico's intercity buses, which carry most of its long trips, are not a mode in this model.
  - Money is valued at Mexican incomes, while construction is costed at US rates.

  Even with money valued at US levels, Mexico City–Guadalajara reaches only 0.16. A serious Mexican
  study would need its own travel data and its own bus mode.
- **Canada and Mexico's populations** are Natural Earth's urban figures (about 2015–2020), and the
  trips are modelled, not observed.
- **Stations sit at each metro area's population-weighted centre.** Access to the station is
  straight-line distance at 60 km/h. Routes are straight lines or one detour, not engineered
  alignments.
- **Values were set for the plan as a whole.** Each project's ratio assumes hourly trains. The finished
  network then gets the trains its loads need, which is why the network's ratio (0.35) differs from the
  sum of its parts.
- **Rides over five hours are not modelled at all.** In reality some travellers would take a long ride,
  so the network's value is understated on the longest corridors and its loads are lower than they
  would be.

## Data and licences

| Data | Source |
|---|---|
| US trips | NextGen NHTS 2022 national OD (FHWA/ORNL), [nhts.ornl.gov/od](https://nhts.ornl.gov/od/) |
| Elevation | AWS Terrain Tiles (Mapzen terrarium): SRTM, GMTED, NED and others. [Attribution](https://github.com/tilezen/joerd/blob/master/docs/attribution.md) |
| Coastline, lakes, cities | [Natural Earth](https://www.naturalearthdata.com/) (public domain) |
| Mode choice, costs, benefits | [Texas Transit](https://github.com/dgoodenough/texas-transit) |
| Map tiles | Esri Canvas basemaps; [Leaflet](https://leafletjs.com/) |

The large raw files (`data/raw/`) are not in git. `tools/build_od.py` and `na/terrain.py` say where each one comes from.
