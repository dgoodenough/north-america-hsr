# North America High-Speed Rail

**Map:** [dgoodenough.github.io/north-america-hsr](https://dgoodenough.github.io/north-america-hsr/).
It has a year slider, four budgets, a trip planner, a "when does my city get a train?" lookup, and a view of how
sure each line is.

Which high-speed lines the United States, Canada and Mexico could build, in what order, and what they would
return. It is built from the intercity model of [Texas Transit](https://github.com/dgoodenough/texas-transit).
The biggest cities take turns, each building its best line out from its own network, from one yearly budget to 2100.

**Tables:** [`study/results.md`](study/results.md). **Review that led to this version:** [`study/review.md`](study/review.md).

## What it finds

At Texas Transit's high-speed spending per person, applied to the whole continent ($95.8B a year):

- **58 lines, 16,668 km, 113 stations, $1.55 trillion.** Most of it is open by 2051; a last group from Hamilton to Detroit opens by 2073.
- **Each dollar returns $0.73.** Fares cover running costs ($41B a year against $27B in 2100), but the
  whole programme does not earn back what it costs to build. A quarter of the money goes to lines that do.
- **340 million riders a year in 2050 and 403 million in 2100.**
- **The Northeast comes first on its own merits.** Washington–New York–Boston does the most good of any
  line and returns $1.15 for each dollar. Toronto–Montreal ($1.10) and Dallas–Houston ($1.05) are next among the big corridors.
- **36 of the 45 cities of 2 million or more get a line, all by 2050.**
  - By 2041: the Northeast, Toronto, Montreal, Texas, Atlanta, Nashville, Charlotte, Florida, Los Angeles, San Francisco and Las Vegas.
  - By 2050: Mexico City, Guadalajara, Monterrey, Puebla, Chicago, Detroit, St. Louis, Pittsburgh, Cleveland, Cincinnati, Columbus and Indianapolis.
- **Canada and Mexico have about 1,500 km each.** Canada also gets Calgary–Edmonton (2041) and Montreal–Quebec City (2044).
- **Nine big cities never get one:** Seattle, Vancouver, Portland, Phoenix, Minneapolis, Denver, Kansas City, San Jose and
  Tijuana. Vancouver–Seattle–Portland returns 6 cents on the dollar even with 2075's population. It would
  need about three times the travel to reach the lowest bar.

### How sure is it?

**7,811 km of the plan is built in all five versions of the model:** the Northeast, Atlanta–Washington, the Texas
triangle, California, Toronto–Montreal–Quebec City, Mexico City–Guadalajara and most of the Southeast's links. Chicago's lines are the
least certain of the big cities': with cooler travellers or dearer lines it never gets one.

| Version | Lines | km | Cost | Return per $1 |
|---|---|---|---|---|
| Main plan | 58 | 16,668 | $1,554B | $0.73 |
| Travellers keener on trains | 74 | 21,938 | $2,080B | $0.89 |
| Travellers cooler on trains | 31 | 10,154 | $979B | $0.65 |
| Lines cost half as much again | 28 | 9,758 | $1,441B | $0.59 |
| Central costs, falling with experience | 79 | 27,055 | $1,511B | $0.95 |

### Other budgets

| Budget a year | Lines | km | Last opens | km open in 2040 | 2050 | 2075 | Return per $1 |
|---|---|---|---|---|---|---|---|
| $24B (a quarter) | 53 | 14,931 | 2100 | 993 | 3,212 | 8,257 | $0.88 |
| $48B (half) | 58 | 16,668 | 2073 | 1,539 | 5,489 | 16,668 | $0.77 |
| **$96B (main plan)** | **58** | **16,668** | **2073** | **4,084** | **14,352** | **16,668** | **$0.73** |
| $192B (double) | 61 | 16,822 | 2073 | 9,422 | 16,458 | 16,822 | $0.71 |

More money mostly builds the same network sooner. At the main rate the money outlasts the lines worth building by about 2050.

## How it works

```
pip install -r requirements.txt
python tools/fetch_data.py    # the raw files                            -> data/raw/ (not in git)
python tools/build_od.py      # today's US travel between NextGen zones  -> data/flows/us_pairs.csv
python tools/build_zones.py   # zones and stations, three countries      -> data/zones/
python tools/build_protected.py   # South Florida's protected land       -> data/network/florida_protected.json
python tools/build_links.py   # candidate links and their terrain        -> data/network/links.json
python study/calibrate.py     # rail's appeal, from trains running today -> study/calibrate.md
python tools/build_plan.py    # the plans (about 40 minutes)             -> docs/data/plan.json, study/results.md
python -m unittest discover tests
```

Every setting is in [`na/params.json`](na/params.json), next to its source or the word *assumption*.

### Travel demand

- **US:** the government's **NextGen NHTS 2022** survey of trips between metro areas, by car, air and rail.
  - Only trips of 50 miles or more count. Between neighbouring metros most trips are short ones across the line.
  - Rural areas and small towns are left out, since they have no single place to put a station.
- **Canada and Mexico** have no such survey, so their trips are estimated from how US cities behave.
  - Each census metro area makes long trips at the rate of US cities as well placed: isolated cities make fewer.
  - It spreads them over the three countries' cities as US cities do (share ∝ population^0.93 / km^1.92).
  - Trips across the US border are set so 9% of Canadians' long trips go to the US, as Statistics Canada finds.
  - Mexico's rate is 40% of that, and half its road trips go by bus (both assumptions).
- **Growth:** US metros follow their 2010s trend, fading over about 30 years, and add up to the Census Bureau's
  projection. Canadian and Mexican cities grow with their country. Each person's trips stay as many as today.

### Who takes the train

This is Texas Transit's model of how travellers choose between car, plane, bus and train.

- **Where trains run today, it starts from their riders** and adds those the time saved would draw. In the Northeast and
  on Brightline it relies on them fully, and on eleven other corridors by half.
- **Elsewhere** it uses a constant fitted on twelve corridors with trains today. Its typical miss is a factor of 1.9
  ([`study/calibrate.md`](study/calibrate.md)), which is why the plan carries a range.
- **Getting to the station and from it** takes 25 and 20 minutes. Trains run at least hourly.
- **Fares** are $15 plus $0.20 a km; 40% of that inside Mexico, about today's first-class bus fare.
- **Rides over five hours** are left to car and air.
- **Benefits:** the travellers' own gain, 11¢ for each car-km and 3¢ for each air passenger-km avoided, and 10% of the
  travellers' gain for the wider economy. An hour counts the same in all three countries.

### Terrain and cost

- **Candidate links:** any two stations up to 650 km apart, unless a third station lies nearly on the
  way (going through it adds 10% or less). A pair left more than 25% further apart by that rule gets its
  link back. That gives 897 links.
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
  - If no detour works, the link is dropped. 70 links detour, and 51 are dropped (most of them across
    the Great Lakes, Lake Michigan, Chesapeake Bay, Lake Pontchartrain or Puget Sound).
- **South Florida's protected land:** lines go round the Everglades, Big Cypress, Lake Okeechobee and the parks, using
  the USGS's boundaries. So Miami's trains run up the Atlantic coast, as Brightline's do. This is the one exception:
  drawing real alignments round parks elsewhere is beyond this study.
- **Approaches and stations:**
  - Cities of a million or more get 12 km of urban approach ($150–300M/km) plus 10 km of town approach,
    and a $600M station.
  - Smaller cities get shorter approaches and a $150M station.
- **Flat, rolling, urban and town rates** are Texas Transit's, from Brightline West, Texas Central and
  California's Central Valley. Mountain and water rates are assumptions, in line with California's
  mountain crossings and Europe's mountain lines.
- **Mexico** costs half as much to build and 70% as much to run. The 2014 Mexico City–Querétaro
  high-speed contract came to about $27M a km in 2025 dollars, against $62M a km on flat ground here.
  That contract figure is from memory and needs a source.
- **Main case:** high rates, and no savings from experience, as in Texas's own best-value schedule.
- These may still be low. California's 2026 draft plan is reported at $126B for San Francisco–Anaheim alone.

### The plan and the budget

- **What can be built:** every single link, and the fastest path between any two cities of a million or more up to 900 km
  apart. A link between two smaller cities can't cross a state, province or national border on its own.
- **What a line is worth:** its benefits on top of everything already started, at the travel of 20 years after it opens,
  against its cost with interest until it opens.
  - It is charged for every train its riders need, on its own track and elsewhere.
  - Every section has to pay its own way, so a good stretch can't carry a poor one.
- **Whose turn it is:**
  - Cities of 2 million or more take one turn each, the one whose line does the most good going first.
  - After that, turns go by population. Neighbours share turns (Los Angeles and Riverside).
  - After every 10 turns, places far from any big city get one.
- **The bar:** a line must return $0.50 for each dollar. A big city's first line needs only $0.25, so that more of them get
  on the network early. That is a policy choice, not a finding.
- **The budget:** half of what Texas Transit's plan spends on high-speed rail, which is $194 a Texan a year. Across 494M
  people half is $48B, reached over 10 years. Texas's full rate builds nearly the same lines, sooner. While the line whose turn it is waits for money, nothing jumps ahead.
- **Already being built:** California's Merced–Bakersfield is taken as open from 2033 at no cost to this budget.

### Go big: everything within reason

The fourth button has Double's budget and four things going rail's way. It is a picture of what could be, not a forecast.

- **People take to trains.** Rail's appeal rises from 2030 as people get used to it: by the calibration's margin of
  error by 2060, and twice that by 2090. A traveller torn evenly between car and train today would pick the train about
  70% of the time.
- **People travel more:** a quarter more long trips each by 2100, about 0.3% a year. The main plan holds them at today's.
- **Canada and the US are on easy terms:** twice today's share of Canadians' long trips go to the US, and a train loses 10
  minutes at the border, not 30.
- **Building gets cheaper with practice:** central costs, falling to 25% less.

## What it leaves out

- **Canadian and Mexican travel is estimated, not observed.** That is the weakest part, Mexico above all.
- **Mexico's new conventional trains** (Mexico City–Querétaro, due 2027) aren't modelled.
- **Lines planned but not funded** aren't assumed: Brightline West, Toronto–Quebec City and Alberta's.
- **Routes are straight lines or one detour,** and stations sit at each metro's centre of population. None of it is engineered.
- **Busy lines' shorter waits** aren't credited to riders, and neither is income growth. Both would raise the returns.
- **A few inputs are from memory, not a document:** today's train times and the 2014 Mexico City–Querétaro contract.

## Data

| Data | Source |
|---|---|
| US trips | [NextGen NHTS 2022](https://nhts.ornl.gov/od/) origin-destination data (FHWA/ORNL) |
| Florida's protected land | [USGS PAD-US](https://www.usgs.gov/programs/gap-analysis-project/science/pad-us-data-overview) |
| What pays for US highways | [FHWA Highway Statistics 2022, table HF-10](https://www.fhwa.dot.gov/policyinformation/statistics/2022/hf10.cfm) |
| US growth | Census Bureau metro estimates 2010–2019 and 2023 National Population Projections |
| Canadian metro areas | Statistics Canada, 2021 Census, as listed by [Wikipedia](https://en.wikipedia.org/wiki/List_of_census_metropolitan_areas_and_agglomerations_in_Canada) |
| Mexican metro areas | [Metrópolis de México 2020](https://www.gob.mx/cms/uploads/sedatu/MM2020_06022024.pdf) (SEDATU, CONAPO, INEGI) |
| Canadian and Mexican growth | [UN World Population Prospects 2024](https://population.un.org/wpp/), medium variant |
| Canadians' trips to the US | [Statistics Canada, National Travel Survey 2019](https://www150.statcan.gc.ca/n1/daily-quotidien/201209/dq201209e-eng.htm) |
| Mexican bus fares | [Telediario, 2024](https://www.telediario.mx/comunidad/autobus-de-cdmx-a-queretaro-cuanto-cuesta-en-2024) |
| California's line | [Governor's office, December 2026](https://www.gov.ca.gov/2026/12/23/governor-newsom-advances-nations-first-high-speed-rail-into-next-phase-of-construction-with-track-installation/) |
| Elevation | AWS Terrain Tiles ([attribution](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)) |
| Coastline, lakes, city points | [Natural Earth](https://www.naturalearthdata.com/) (public domain) |
| Travellers' choices, costs, benefits | [Texas Transit](https://github.com/dgoodenough/texas-transit) |
| Map | Esri Canvas basemaps; [Leaflet](https://leafletjs.com/) |

## License

[MIT](LICENSE). Covers the code and my own network data, not the third-party datasets or basemaps.
