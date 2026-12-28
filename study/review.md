# Review of the North America high-speed rail study

28 December 2026. This covers the code, data, assumptions, results, README and map as of `7cb680e`.
It recommends changes and makes none. Tests ran in a scratch copy.

**Since then:** the recommendations have been carried out, and the numbers below describe the version before that.
The current results are in `study/results.md`. Not done: a licence (the owner's choice), Mexico's fares and
trips from Mexican data, and original sources for the inputs marked in the README.

## Verdict

The Northeast, Texas, Florida, Atlanta-Washington and Toronto-Montreal hold up under every correction
I tried. The size of the plan and its value do not. Demand is overstated in three separate ways, and
each line's value leaves out most of the trains the finished network has to run. Fix those before
adding features.

| Plan at $95.8B a year | Projects | Cost | Riders in 2100 | Return per $1 |
|---|---|---|---|---|
| **Published** | 149 | $3.77T | 985M | README: 0.96. With the trains it needs: **0.66** |
| Demand corrected (1-3 below) | 112 | $2.99T | 668M | 0.52 |
| ... with Texas's short-trip penalty | 106 | $2.94T | 543M | 0.43 |
| ... with the penalty refitted to today's trains | 124 | $3.46T | 735M | 0.57 |
| ... with Texas's penalty and 25 minutes to the station | 84 | $2.40T | 408M | 0.33 |

"Return per $1" discounts the whole programme's benefits, fares and running costs at 3%, over 50 years
for each line, with trains sized to the loads. Corrected rows are valued with their own corrected
model. The corrected runs also include the hub fix (6 below).

- **In every version:** 19,000 of the published 38,300 km.
- **Gone in every corrected version:** Vancouver-Seattle-Portland and Denver.
- **Only in the most favourable corrected version:** Mexico City-Guadalajara. Census populations
  (4 below) would help it, but in the test it still reached only 0.20.

## Fix first: these change the answer

### 1. Trips are counted as intercity when they aren't

The model takes every trip between two metros whose centres are 80 km apart. The survey also records
how long each trip was, and **29% of those trips were under 50 miles**: suburb to neighbouring suburb,
which no one would make by high-speed train. For Los Angeles-Riverside it is 70%.

- Los Angeles-Riverside falls from 3.10 to 0.86, and Phoenix-Tucson from 0.70 to 0.29.
- The Northeast barely moves (1.51 to 1.48).
- **Do:** keep only trips of 50 miles or more in `tools/build_od.py`, using the `vehicle_*mi`,
  `air_*mi` and `rail_*mi` columns.

### 2. Canadian and Mexican demand is too high for isolated cities

The model gives every city the same number of long trips per person. US cities show otherwise: isolated
ones make far fewer. Tried on the 20 most isolated US cities, the method predicts 2.15 times their real
travel, and 5.6 times for Seattle-Portland.

- **Outside check:** Alberta's study reported nearly 10M trips a year in the whole Calgary-Edmonton
  corridor in 2006. The model has 17M between the two cities alone.
- **Outside check:** C.D. Howe puts the benefits of Toronto-Quebec City at under half its cost. The
  model gives Toronto-Montreal 1.4 on today's travel and 2.1 by 2060.
- With 1 and 2 applied, Calgary-Edmonton falls from 1.21 to 0.27 and Toronto-Montreal from 1.43 to 0.83.
- **Do:** let trips per person rise with how much is nearby, as fitted on US cities (elasticity about
  0.2 on real long trips).

### 3. Growth is counted twice

A pair's trips grow with both cities' populations multiplied together. If everyone's city grows 10%,
trips grow 19%, so each person travels more every decade. By 2080 people are up 17% and trips 38%.

- Riders at 2060 travel are 7% too high in the Northeast and about 20% too high in Texas and Florida.
- **Do:** use the standard growth-factor method (Fratar), which holds trips per person steady.

### 4. Canadian and Mexican populations are not metro areas

You asked for metro areas, and I told you the populations were fine. That was true only of the US. The
rest are older urban figures from a map dataset:

| City | In the model | Census metro area |
|---|---|---|
| Toronto | 5.2M | 6.2M |
| Calgary | 1.11M | 1.48M |
| Edmonton | 1.06M | 1.42M |
| Monterrey | 3.7M | 5.3M |
| Guadalajara | 4.2M | 5.3M |
| Queretaro | 0.96M | 1.59M |

- This pulls the other way from 2. In the corrected model Toronto-Montreal rises from 0.96 to 1.34 at
  2060 travel, and Calgary-Edmonton from 0.30 to 0.60.
- It would also make Toluca and Tijuana hubs.
- **Do:** use the 2021 Canadian and 2020 Mexican census metro areas.

### 5. Lines are valued with an hourly train the network can't run on

Each line is charged for one 400-seat train an hour. In 2100, 204 of the 262 links need more. Running
costs come to $67-80B a year, not the $30B used, against $91B in fares.

- The published plan returns about 0.66 per dollar (roughly 0.75 if trains are matched exactly to
  loads), not 0.96.
- Riders are also given a half-hourly service while only an hourly one is paid for.
- Even a plan limited to lines scoring 1.0 or better returns 0.71 once its trains are paid for.
- **Do:** charge each candidate for the extra trains it causes across the network, and report the whole
  programme's return as the headline.

### 6. The short-trip setting I changed was not a clear improvement

I replaced Texas's short-trip penalty (4.36) with a gentler one (2.55) fitted to the Northeast. The
Northeast no longer needs it, because its existing riders are now in the model. Tested on 11 other
corridors with trains today:

| Setting | Average prediction / actual | Typical miss |
|---|---|---|
| Now (2.55) | 1.5 times | 2.5 times |
| Texas (4.36) | 0.6 times | 2.3 times |
| Refitted (constant 1.0, slope 4.5) | about 1 | 1.8 times |

- The current setting predicts 4,262 Los Angeles-San Diego riders a day; the survey has 591.
- **Station access is also too generous.** Texas cut access from 25 to 10 minutes because it counted
  the drive to the station separately. This model doesn't count the drive, so everyone is 10 minutes
  from the train. It predicts about 8,300 Miami-Orlando riders a day on Brightline's schedule; Brightline
  carries roughly 4,100 to 5,200.
- **Do:** use 25 and 20 minutes, then refit the constant and slope together on all corridors with trains
  today, Brightline included, and show the range.

## Fix next: the plan's rules

- **Some turns are spent far from the city.** 11 of 144 hub turns build something more than 350 km from
  the hub (Detroit's third turn is Hagerstown-Baltimore), because the check looks at stations already
  built. Checking only new links fixes it and barely changes the total ($3.73T).
- **Every hub gets equal turns.** Atlanta and Charlotte get 8, New York and Chicago 4, San Jose 2. Give
  turns in proportion to population, and treat neighbours such as Los Angeles and Riverside as one hub.
- **The rotation itself is cheap, so keep it.** In the corrected model it returns 0.43, against 0.46 for
  best-value-first, and reaches 21 big cities by 2040 instead of 18.
- **The 0.25 bar lets in too much.** 65% of the published spending goes to lines returning under $1 per
  $1. In the corrected model:

  | Bar | Projects | Cost | Return per $1 |
  |---|---|---|---|
  | 0.25 | 106 | $2.94T | 0.43 |
  | 0.5 | 63 | $1.90T | 0.52 |
  | 1.0 | 22 | $665B | 0.71 |

  A bar of 0.5 keeps 31 of the 43 big cities on the network by 2050, against 33.
- **Spending jumps to $95B in the first year,** with 21 lines started at once. Ramp up over 10 years.
- **Projects already under way are ignored.** Mexico City-Queretaro is under construction, due late 2027,
  with fares reported at 150-200 pesos. The model charges about $58 and concludes the line isn't worth
  building. California's Central Valley, Toronto-Quebec City and Alberta also have active programmes.
  Take committed lines as given, and set Mexican fares from Mexican prices.
- **Costs may be low.** The model builds San Francisco-San Diego for $106B. California's 2026 draft plan
  is reported at $126B for San Francisco-Anaheim alone, and another report of the same plan says $231B.
- **Money spent before opening carries no cost of time.** Counting it adds roughly 12% to each project.

## Fix now: small and certain

- **The map's trip lookup ignores your picks.** Choosing a station does nothing until the year or budget
  changes. It has been broken since the first version. It needs one listener on each menu.
- **The trip menus list stations the chosen plan never builds:** 98 of them on the quarter budget.
- **README errors:**
  - "one Canadian long trip in eight" goes to the US: the model produces one in five.
  - "~70M" of today's rail riders on the replaced routes: it is 59M.
  - The 0.96 average needs the caveat in 5.
- **`na/params.json`** says Austin's growth is 1.9% a year in 2040; the code gives 1.4%.
- **Salt Lake City and Laredo are cut off from the network.** The rule that skips a link passing near a
  third city can drop both alternatives. Fix it, but don't expect lines: the Salt Lake City links score
  0.02 at best and San Antonio-Laredo-Monterrey 0.08.
- **US metros together outgrow the national projection** by about 5% by 2100. Scale them to match.

## The repo

- **No tests.** Four would have caught most of this: trips per person stay steady under growth; today's
  riders are reproduced; every hub turn is near its hub; the README's numbers match `plan.json`.
- **It rebuilds.** Running the data tools on the raw files gives exactly the committed data.
- **A newcomer couldn't rebuild it.** There is no `requirements.txt`, no download script for the Natural
  Earth and Census files, and no source given for `data/zones/nextgen_zones.csv`. There is no licence.
- **Several inputs have no checkable source:** the UN projections, the Mexican and Canadian trip rates,
  the 2014 Queretaro contract and the Amtrak times in `rail_today.csv`. I supplied them from memory or
  from search summaries. Source them or mark them as assumptions.

## The map: worth adding

- Line thickness by ridership, so the trunk lines stand out from the spurs.
- "When does my city get a train?" lookup.
- Miles for US readers, and a link that remembers the year and budget.
- Shading for how sure each line is: in every version of the model, or only some.
- Plain labels: "Texas rate" means nothing to a new visitor.

## Suggested order

1. The small, certain fixes.
2. Demand (1-4), then refit the train setting (6).
3. Running costs inside each line's value (5), and the plan's rules.
4. Tests, then one re-run, then the map additions.

## What I checked, and how far to trust it

- The corrected runs combine 1, 2 and 3. They do not include census populations (4), which I tested only
  on single corridors, or train costs inside the choice of lines (5). A full re-run will move the numbers
  again.
- Populations: the Mexican figures come from a table citing the 2020 census, and Calgary and Edmonton
  from a list citing the 2021 census. Toronto's is from memory.
- The train times and frequencies behind the 11-corridor test are approximate and from memory. The survey
  is modelled from location data, and its rail counts are thin on small corridors.
- Outside figures were read from search results, not from the original documents.

Sources:
[Calgary-Edmonton study summary](https://blog.mastermaq.ca/2009/07/07/highlights-from-the-alberta-high-speed-rail-report/),
[Toronto-Quebec City, C.D. Howe](https://cdhowe.org/publication/high-speed-rail-cant-arrive-fast-enough/),
[Brightline 2025](https://www.wlrn.org/light/business/2025-11-25/brightline-fares-floridae),
[Mexico City-Queretaro](https://www.proyectosmexico.gob.mx/en/ppp07-tren-mexico-queretaro/),
[California cost, $126B](https://cal.streetsblog.org/2026/03/03/new-draft-ca-high-speed-rail-business-plan-is-less-costly-than-the-2022-plan),
[California cost, $231B](https://www.ktvu.com/news/california-high-speed-rail-cost-soars-231-billion),
[Mexican metro areas](https://en.wikipedia.com/wiki/Metropolitan_areas_of_Mexico),
[Canadian metro areas](https://wikipedia.com/wiki/List_of_metropolitan_areas_in_Canada).
