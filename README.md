# North America High-Speed Rail

A high-speed rail plan for the United States, Canada and Mexico, built from the intercity model of
[Texas Transit](https://github.com/dgoodenough/texas-transit). The biggest cities take turns, each
building its best-value line out from its own network. Construction is paid for from a yearly budget,
year by year to 2100, as each metro area grows.

**Map:** [dgoodenough.github.io/north-america-hsr](https://dgoodenough.github.io/north-america-hsr/) (GitHub Pages, from `docs/`). It has a year slider,
four budgets (each its own plan), a trip lookup, and every project in the order it starts.
**Tables:** [`study/results.md`](study/results.md).

## What it finds

At Texas Transit's high-speed spending rate per person, applied to the whole continent ($95.8B a year):

- **149 projects, 38,336 km, 207 stations, $3.77 trillion** at high costs. The last line opens in 2072.
- **Stations by country:** 187 in the US, 12 in Canada and 8 in Mexico. Canada has 1,973 km of line and Mexico 819 km.
- **585 million riders a year in 2050, 985 million in 2100.** These counts include today's ~70M rail riders on the routes the new lines replace.
- **The projects' benefit-cost ratios, weighted by capital, average 0.96.**
- **21 lines start in 2027, one or more for most of the biggest cities.**
  - **The Northeast Corridor, Washington–New York–Boston, comes first** (ratio 1.66, open 2037).
  - Atlanta–Washington, Orlando–Miami and Dallas–San Antonio and Houston–Waco.
  - Los Angeles–Riverside and San Francisco–San Diego.
  - Phoenix–Tucson, plus Chicago–Detroit–Toronto and Minneapolis–Chicago.
  - **Canada:** Toronto–Montreal, Calgary–Edmonton and Vancouver–Seattle.
  - **Mexico:** Mexico City–Guadalajara and Monterrey–San Antonio.
- **Chicago gets its first line in 2037, and so does New York.**
  - 29 of the 43 cities of 2 million or more have a line open by 2037, and all but two by 2047.
  - The two exceptions: Denver comes last (2065), and Puebla never gets one.
- **Cascadia gets its lines as it grows:** Vancouver–Seattle opens in 2034, Seattle–Portland in 2042 and Portland–Salem–Eugene in the 2050s.
- **Small cities join through their own state.** Roanoke and Lynchburg connect by way of Charlottesville and Richmond, not Greensboro.

Other budgets. Each one is its own plan, because what is worth building depends on when it opens:

| Budget a year | Projects | km | Last opens | km open in 2040 | 2050 | 2075 |
|---|---|---|---|---|---|---|
| $24B (a quarter) | 38 | 14,837 | 2100 | 2,158 | 4,057 | 9,551 |
| $48B (half) | 113 | 31,628 | 2100 | 4,134 | 7,949 | 19,991 |
| **$96B (Texas rate)** | **149** | **38,336** | **2072** | **8,595** | **17,660** | **38,336** |
| $192B (double) | 152 | 39,390 | 2061 | 16,484 | 36,783 | 39,390 |

**Sensitivities, at the Texas rate:**

- **Central costs, with a continental delivery office learning as it builds.** The plan grows to 176 projects and
  45,791 km for $2.57T, finished by 2059. Mexico gains the most: Querétaro–Monterrey, Mexico City–Puebla,
  Mexico City–Toluca, León–Aguascalientes and Torreón–Saltillo.
- **Texas's steeper short-trip penalty.** The plan shrinks to 124 projects. Cascadia and Denver never get a line,
  and Chicago's first slips to 2044.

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
  - **Today's trains stay in the model.** The new line is valued as an improvement on them: today's
    share plus the time it saves, using Amtrak's timetable between the Northeast's metros.
    Fares are counted net of what today's riders already pay.
  - **The rest-of-state zones (rural and small-town America) are left out of rail demand,** since they
    have no single place to put a station.
- **Canada and Mexico:** cities of 250,000 or more, from Natural Earth's populated places.
  - Each city makes the US rate of long trips per resident: 1.0 in Canada and 0.4 in Mexico, about
    Mexico's domestic air trips per person against the US's.
  - It spreads them over the three countries' cities and towns (down to 50,000) as US cities spread theirs.
  - The spread follows a destination model fitted on US metros: share ∝ pop^0.88 / km^2.29. This
    concentrates Toronto's trips on Montreal and Ottawa instead of diluting them the way a plain
    gravity model does.
  - A destination across a border counts at 0.1, about one Canadian long trip in eight going to the US.
  - Toronto–Montreal comes to about 31,000 trips a day and Vancouver–Seattle about 23,000.
- **Mexico:** half of road trips are by bus, which joins air in the nest the new train enters.
- **Growth:**
  - **US:** each metro grows at the Census Bureau's national rate (2023 projections) plus its 2010–2019
    lead over the nation, fading over about 30 years. By 2080 Austin is 1.95 times its 2020 size,
    Seattle 1.42 times and Detroit 0.96 times.
  - **Canada and Mexico:** cities grow with their country (UN medium variant: Canada 53.6M and Mexico
    130M by 2100).
  - A pair's trips grow with the product of its two ends' populations. Nothing grows after 2100.

### Mode choice

This is Texas Transit's pivot-point nested logit.

- **Nest:** air, bus and today's trains share a nest with the new train (scale 0.6).
- **Short trips:** rail's constant falls below 300 km, by 2.55 per log of distance. That is the slope
  that reproduces today's rail shares between the Northeast's metros, North America's largest observed
  intercity rail market. Texas used 4.36, fitted to Brightline; that is a sensitivity.
- **Fares:** $15 + $0.20/km.
- **Out-of-vehicle time:** trains every 30 minutes, plus access and terminal time.
- **Access:** a zone's own metro station costs no extra time, whether or not NextGen splits the metro by state.
- **Induced trips:** 10% extra.
- **Benefits:** travellers' gain is the change in logsum, in dollars. On top of that:
  - 11¢ for each car-km taken off the road;
  - 3¢ for each air passenger-km;
  - 10% of the travellers' gain for agglomeration.
- **One value of time across the continent.** The budget is pooled per resident across all three
  countries, so every resident's hour counts the same.
- **Rides over five hours are left to car and air.** The model was calibrated on trips of about
  300 km. Stretched to 1,500 km, its time coefficients would move nearly every driver onto an
  eight-hour train.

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
- **Mexico** costs half as much to build and 70% as much to run. The 2014 Mexico City–Querétaro
  high-speed contract came to about $27M a km in 2025 dollars, against $62M a km on flat ground here.
- **Main case:** high rates and no learning, as in Texas's own best-ratio schedule.

### The plan and the budget

- **Candidates:**
  - Every single link, except one between two cities under a million people in different states,
    provinces or countries. A small city joins through its own state's network.
  - For every pair of million-plus cities up to 900 km apart, the fastest path between them as one
    project. A big-city corridor crosses state lines wherever it runs.
- **Value:** each candidate is valued on top of everything already started, at the travel of 20 years
  after it opens, the middle of 50 years at 3% in present-value terms. The ratio is its gain plus any
  operating surplus, over its capital plus any operating deficit.
- **Order, radiating out from the biggest places:**
  - The 43 cities of 2 million or more take turns, biggest first.
  - At its turn, a city builds its best line leaving from its own network within 350 km of it, if that
    returns at least 0.25. Otherwise it passes.
  - After every 10 city turns, the rest of the continent gets a turn: the best line with no station
    within reach of a big city. This covers Alberta, the Gulf Coast, the Mountain West and southern Mexico.
- **Budget:** Texas Transit's best-ratio plan spends $429B on high-speed rail over 2025–2100 for
  29.1M Texans, which is $194 a person a year. Across 494M North Americans that is $95.8B a year.
  - A project takes 6 years plus half a year per 100 km, at most 10.
  - It spends evenly over those years and starts in the first year the budget has room for it.
  - While the project whose turn it is waits for money, nothing jumps ahead of it.
- **Trains:** the finished network's loads in 2100 set each link's trains.
  - Every 120, 60 or 30 minutes with 400-seat trains.
  - Busier than that, double-length trains, as often as every 3 minutes, at 1.6 times the cost per km.
  - Running costs are Texas's: $40 a train-km and $0.25M a track km a year.

## Caveats

- **Mexico is still thin.** Mexico City–Guadalajara, León–Irapuato and Monterrey–San Antonio get built.
  - Mexico City's short corridors (Puebla, Querétaro, Toluca) don't pass under main-case costs. At US-level
    fares ($58 for Mexico City–Querétaro), the train loses most short trips to cheap buses.
  - With central costs and learning they do pass.
  - Mexican travel is modelled, not observed. A serious Mexican study would need its own travel data,
    bus fares and times, and a view on what fares Mexican riders would pay.
- **Canada and Mexico's populations** are Natural Earth's urban figures (about 2015–2020), grown at
  national rates. Their trips are modelled, not observed.
- **The hub rotation is a policy, not an optimum.** It spreads lines across cities at some cost in total
  value. Its projects' capital-weighted ratio is 0.96. Pure best-ratio order would build more of Florida,
  Texas and the Southeast first.
- **Stations sit at each metro area's population-weighted centre.** Routes are straight lines or one
  detour, not engineered alignments.
- **Each project's ratio assumes hourly trains.** Busy links in the finished network need many more
  trains, which cost more and carry more.
- **Rides over five hours are not modelled at all.** In reality some travellers would take a long ride.
- **No growth in incomes or value of time.** Money is in 2025 dollars throughout.

## Data and licences

| Data | Source |
|---|---|
| US trips | NextGen NHTS 2022 national OD (FHWA/ORNL), [nhts.ornl.gov/od](https://nhts.ornl.gov/od/) |
| US growth | Census Bureau metro estimates 2010–2019 and 2023 National Population Projections |
| Canada and Mexico growth | UN World Population Prospects 2024, medium variant |
| Today's NEC train times | Amtrak timetables (data/flows/rail_today.csv) |
| Elevation | AWS Terrain Tiles (Mapzen terrarium): SRTM, GMTED, NED and others. [Attribution](https://github.com/tilezen/joerd/blob/master/docs/attribution.md) |
| Coastline, lakes, cities | [Natural Earth](https://www.naturalearthdata.com/) (public domain) |
| Mode choice, costs, benefits | [Texas Transit](https://github.com/dgoodenough/texas-transit) |
| Map tiles | Esri Canvas basemaps; [Leaflet](https://leafletjs.com/) |

The large raw files (`data/raw/`) are not in git. `tools/build_od.py` and `na/terrain.py` say where each one comes from.
