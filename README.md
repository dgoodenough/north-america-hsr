# North America High-Speed Rail

**Map:** [dgoodenough.github.io/north-america-hsr](https://dgoodenough.github.io/north-america-hsr/).
It has a year slider, three plans (Main Plan, Go Big and All Aboard), a trip planner, a "when does my city get a train?" lookup, and a view of how
sure each line is.

Which high-speed lines the United States, Canada and Mexico could build, in what order, and what they would
return. It is built from the intercity model of [Texas Transit](https://github.com/dgoodenough/texas-transit).
The biggest cities take turns, each building its best line out from its own network, from one yearly budget to 2100.

**Tables:** [`study/results.md`](study/results.md). **Review that led to this version:** [`study/review.md`](study/review.md).

## What it finds

The main plan spends $48B a year across the three countries, half of Texas Transit's high-speed spending per person:

- **57 lines, 16,713 km, 113 stations, $1.56 trillion.** They open steadily from 2038 to 2073.
- **Fares cover running costs:** $41B a year against $27B in 2100. Counting travellers' time, safety and cleaner air,
  each dollar spent returns $0.77, and a quarter of the money goes to lines that return more than they cost.
  - Roads don't pay their own way either. Fuel taxes, vehicle taxes and tolls covered
    [51% of US highway spending in 2022](https://www.fhwa.dot.gov/policyinformation/statistics/2022/hf10.cfm).
- **195 million riders a year in 2050 and 403 million in 2100.**
- **The Northeast comes first on its own merits.** Washington–New York–Boston does the most good of any
  line and returns $1.15 for each dollar. Toronto–Montreal ($1.10) and Dallas–Houston ($1.06) are next among the big corridors.
- **36 of the 45 cities of 2 million or more get a line.**
  - By 2043: the Northeast, Toronto, Montreal, Texas, Atlanta, Charlotte and Nashville.
  - By 2048: Los Angeles, Las Vegas, San Diego, San Francisco, Sacramento, Miami, Tampa and Orlando.
  - By 2062: Mexico City, Guadalajara, Monterrey, Puebla, Toluca, Indianapolis, Pittsburgh, Chicago (2057), St. Louis, Detroit,
    Cincinnati, Columbus and Cleveland.
- **Canada and Mexico have about 1,500 km each.** Canada also gets Calgary–Edmonton (2048) and Montreal–Quebec City (2055).

### The cities that miss out

Nine big cities get no line in the main plan: Seattle, Vancouver, Portland, Phoenix, Minneapolis, Denver, Kansas City, San Jose and
Tijuana. It isn't mainly their size: Phoenix is as big as Boston. What counts is how many people live within about 500 km, how
many of them travel there, and the ground between. A city's first line has to return $0.25 for each dollar, and later ones $0.50.

| Line | Returns, main plan | Returns, Go Big | What holds it back |
|---|---|---|---|
| Las Vegas–Phoenix–Tucson | $0.24 | $1.01 | Mountains: about 30% of the way |
| Chicago–Minneapolis | $0.20 | $0.72 | 620 km with little on the way |
| New York–Montreal | $0.15 | $1.03 | The border |
| Boston–Montreal | $0.12 | $0.84 | The border, and New England's mountains |
| Vancouver–Seattle–Portland | $0.07 | $0.41 | Few people nearby, and the border |

These are for each line on its own, on top of the finished main plan, at 2080's travel.

### How sure is it?

**8,203 km of the plan is built in all five versions of the model:** the Northeast, Atlanta–Washington, the Texas
triangle, California, Florida, Toronto–Montreal–Quebec City and Mexico City–Guadalajara. Chicago's lines are the
least certain of the big cities': with cooler travellers or dearer lines it never gets one.

| Version | Lines | km | Cost | Return per $1 |
|---|---|---|---|---|
| Main plan | 57 | 16,713 | $1,557B | $0.77 |
| Travellers keener on trains | 74 | 22,221 | $2,094B | $0.94 |
| Travellers cooler on trains | 31 | 10,112 | $976B | $0.67 |
| Lines cost half as much again | 31 | 10,816 | $1,562B | $0.59 |
| Central costs, falling with experience | 83 | 27,359 | $1,524B | $0.99 |

### The other two plans

| Plan | Lines | States | Provinces | km | Last opens | km open in 2040 | 2050 | 2075 | Return per $1 |
|---|---|---|---|---|---|---|---|---|---|
| **Main Plan, $48B a year** | 57 | 22 | 3 | 16,713 | 2073 | 1,539 | 5,525 | 16,713 | $0.77 |
| **Go Big, $96B a year** | 160 | 39 | 4 | 43,877 | 2077 | 6,750 | 23,673 | 43,519 | $1.29 |
| **All Aboard, $96B a year** | 170 | 48 | 6 | 49,200 | 2077 | 6,750 | 23,673 | 48,491 | $1.21 |

**Go Big** has twice the money and [everything within reason going rail's way](#go-big-everything-within-reason). It more than
pays for itself, and carries 1.25 billion riders a year in 2100. Phoenix gets a train in 2041; Minneapolis, Seattle, Vancouver and
Portland in 2047; Kansas City in 2048. New York–Montreal opens in 2052. Only Denver and Tijuana still miss out.

**All Aboard** is Go Big plus [lines to the largest city of every mainland state it misses, and of Manitoba and
Saskatchewan](#all-aboard-the-largest-city-in-every-state): ten lines and a stop, for $302B more. They are all open by
2077, and the network as a whole still returns more than it costs.

### Beside the world's lines

[The comparison page](https://dgoodenough.github.io/north-america-hsr/compare.html) puts the plans next to the lines running today
that were built new for 250 km/h or more. One score covers them all: how many people a line joins and how far apart they are,
with Paris–Lyon at 100.

| Network | Lines | km | Middle score |
|---|---|---|---|
| Main Plan | 57 | 16,713 | 73 |
| Go Big | 160 | 43,877 | 55 |
| All Aboard | 170 | 49,200 | 49 |
| Europe | 42 | 8,933 | 90 |
| China | 67 | 29,237 | 354 |
| Japan | 7 | 2,891 | 385 |
| South Korea | 4 | 847 | 1,127 |
| Taiwan | 1 | 351 | 699 |
| Morocco | 1 | 186 | 35 |
| Saudi Arabia | 1 | 453 | 54 |
| Indonesia | 1 | 143 | 2,869 |

- **The Main Plan would sit comfortably in Europe.** 56 of its 57 lines score as high as lines Europe already runs, and
  45% of its length beats the middle of Europe's. For Go Big it is 30%, and for All Aboard 27%.
- **China, Japan and South Korea are in a league of their own,** with larger cities closer together.
- **It isn't a forecast of riders.** It leaves out terrain, cost, fares and how much people already take the train. China's,
  Canada's and Morocco's people are counted differently from everyone else's, because the settlement map lacks them.
  The result moves with how near a station people have to live: counting only those within 15 km, the Main Plan's share falls to
  23%. [Tables and other settings](study/world.md).

## How it works

```
pip install -r requirements.txt
python tools/fetch_data.py    # the raw files                            -> data/raw/ (not in git)
python tools/build_od.py      # today's US travel between NextGen zones  -> data/flows/us_pairs.csv
python tools/build_zones.py   # zones and stations, three countries      -> data/zones/
python tools/build_protected.py   # South Florida's protected land       -> data/network/florida_protected.json
python tools/build_links.py   # candidate links and their terrain        -> data/network/links.json
python tools/build_all_aboard.py survey   # small cities on the way to the states Go Big misses -> data/network/all_aboard.json
python study/calibrate.py     # rail's appeal, from trains running today -> study/calibrate.md
python tools/build_plan.py    # the plans (an hour or more)              -> docs/data/plan.json, study/results.md
python tools/build_all_aboard.py   # check All Aboard still takes the cheapest way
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
  people half is $48B, reached over 10 years. At Texas's full rate the same assumptions build nearly the same lines, only sooner. While the line whose turn it is waits for money, nothing jumps ahead.
- **Already being built:** California's Merced–Bakersfield is taken as open from 2033 at no cost to this budget.

### Go Big: everything within reason

The second button has Texas's full rate, $96B a year, and four things going rail's way. It is a picture of what could be, not a forecast.

- **People take to trains.** Rail's appeal rises from 2030 as people get used to it: by the calibration's margin of
  error by 2060, and twice that by 2090. A traveller torn evenly between car and train today would pick the train about
  70% of the time.
- **People travel more:** a quarter more long trips each by 2100, about 0.3% a year. The main plan holds them at today's.
- **Canada and the US are on easy terms:** twice today's share of Canadians' long trips go to the US, and a train loses 10
  minutes at the border, not 30.
- **Building gets cheaper with practice:** central costs, falling to 25% less.

### All Aboard: the largest city in every state

The third button is Go Big plus lines to the largest metro area of each mainland state it misses: Denver, Salt Lake City, Omaha,
Albuquerque, Boise, Huntington, Sioux Falls, Billings and Cheyenne. Delaware's is Philadelphia's, so Wilmington gets a stop on the
line that already passes. Des Moines joins too: Go Big reaches Iowa only at Davenport.

In Canada it adds Winnipeg and Saskatoon. A province counts if it has more people than Wyoming, the smallest state, and isn't in the
Maritimes, so there's no tunnel to Newfoundland and no line to Yellowknife.

| Line it adds | Opens | km | Cost | Return per $1 |
|---|---|---|---|---|
| Rochester, Minnesota–Des Moines–Omaha | 2061 | 512 | $21B | $0.40 |
| Lexington–Huntington, West Virginia | 2059 | 200 | $10B | $0.23 |
| Oklahoma City–Colorado Springs–Denver | 2063 | 1,031 | $52B | $0.16 |
| Denver–Cheyenne–Salt Lake City | 2063 | 971 | $68B | $0.03 |
| Logan, Utah–Boise | 2063 | 515 | $39B | $0.16 |
| Edmonton–Saskatoon | 2063 | 508 | $24B | $0.20 |
| Omaha–Sioux Falls | 2061 | 276 | $13B | $0.28 |
| Amarillo–Albuquerque | 2063 | 463 | $25B | $0.09 |
| Pocatello–Idaho Falls–Billings | 2063 | 496 | $36B | $0.19 |
| Fargo–Winnipeg | 2077 | 351 | $14B | $0.15 |

- **How they are joined:** by the cheapest set of links that reaches all of those cities from Go Big's network, found exactly
  ([`tools/build_all_aboard.py`](tools/build_all_aboard.py)). It can pass through any metro area in the travel survey, however small.
- **Order:** the largest city first, as soon as Go Big leaves the money, from 2052. Winnipeg waits for Go Big's own line to
  Fargo, which opens in 2077.
- **They are there for reach, not return.** Most cross a lot of open country between a few cities.
- **It isn't one network.** The Rockies join the East through Oklahoma City, but California, the Pacific Northwest and
  Alberta stay separate.
- Wilmington's riders aren't counted, and through trains aren't slowed for the stop.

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
| High-speed lines elsewhere | Wikipedia's lists of [high-speed lines](https://en.wikipedia.org/wiki/List_of_high-speed_railway_lines) and [China's](https://en.wikipedia.org/wiki/List_of_high-speed_railway_lines_in_China), and the articles on China's regional lines (December 2026) |
| People near stations, here and abroad | [High Resolution Settlement Layer](https://registry.opendata.aws/dataforgood-fb-hrsl/) (Meta and CIESIN, Columbia University; CC BY 4.0) |
| Chinese and Moroccan cities | [UN World Urbanization Prospects](https://population.un.org/wup/), 2018 and 2025 editions (CC BY 3.0 IGO) |
| Elevation | AWS Terrain Tiles ([attribution](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)) |
| Coastline, lakes, city points | [Natural Earth](https://www.naturalearthdata.com/) (public domain) |
| Travellers' choices, costs, benefits | [Texas Transit](https://github.com/dgoodenough/texas-transit) |
| Map | Esri Canvas basemaps; [Leaflet](https://leafletjs.com/) |

## License

[MIT](LICENSE). Covers the code and my own network data, not the third-party datasets or basemaps.
