## What this tool is, and isn't

A **screening tool**: a fast, transparent first look at whether a stretch of California coast should wait, armor (rock revetment or concrete seawall), add sand, or plan a managed retreat, and when to start. It uses public data and simple, stated formulas. It is **not** an engineering study, a flood model, or a substitute for a city's vulnerability assessment. Use it to frame the decision and the questions to ask, then confirm with a site-specific study.

## How it works

**1. When erosion reaches each home**

- **Year reached** = start year + distance ÷ erosion rate.
- **Distance** is measured to the cliff edge when one is entered (a building is condemned when the cliff edge reaches it; counted from today), otherwise to the USGS 2016 shoreline (counted from 2016, or from the year an existing wall is expected to fail).
- **Erosion rate** at each home = (distance to the 1998 shoreline, or 2002 in Northern California − distance to the 2016 shoreline) ÷ years between surveys. Rates of zero or less (shorelines held in place by a wall) fall back to the area's rate. The *Erosion speed* slider multiplies every rate.
- The street and the pipes under it use the area's rate.
- **Projected rates (optional):** instead of measured history, each home's rate can come from the USGS CoSMoS-COAST model's 2100 shoreline with 0.5, 1 or 2 m of sea-level rise (Case 3: erosion not stopped by walls, beaches not assumed to grow). The rate is how far the shoreline moves between the model's starting line and its 2100 line, measured along the line from the shore to the home, divided by the 80 years from 2020 to 2100.

**2. What each option costs, every year from 2026 to 2100**

| Option | Costs counted |
|---|---|
| Wait (do nothing) | Each home's value plus demolition, in the year erosion reaches it; the street and pipes when reached; storm repairs to an existing wall until it fails |
| Managed retreat | Buying each home out (value + buyout premium) plus demolition, a set number of years before erosion arrives; moving the street and pipes; removing existing armor |
| Rock revetment / concrete seawall | Building now and rebuilding on a cycle; the value of beach visits lost once the beach in front of the wall is gone (year = 2017 + beach width ÷ beach erosion rate) |
| Beach nourishment | Refilling the beach with sand on a cycle, sooner if erosion speeds up; homes, street and beach are kept while the sand keeps coming |

**3. Today's dollars.** Each year's cost is divided by (1 + discount rate)^(year − 2026) and added up. A 3% rate is standard for public projects.

**4. The answer**

- **Recommendation:** the cheapest option other than waiting, and whether it beats waiting by 2100.
- **Acting becomes cheaper in:** the first year from which the running total for acting stays below waiting.
- **Start planning by:** the earlier of that year and the first loss minus the buyout lead time.
- **Warning sign:** act when the cliff edge or shoreline is within (erosion rate × lead time) of the first building.
- **Phased plan:** tries "add sand until year *T*, then wait, retreat or armor" for every *T* in 5-year steps and reports the cheapest.
- **What-if tests:** the whole model is rerun with one assumption changed at a time (sea-level scenario, erosion 20% and 40% slower or 2x faster, beach value $10 or $0, all costs halved or doubled, 30% buyout premium, and wall failure years where relevant). The saving range shown with the answer is the lowest and highest saving across these tests.

**5. Who's affected**

- **Households:** housing units in listed homes reached by 2100 (apartment buildings list their unit counts), **plus every other building along the same stretch of coast** that erosion reaches by 2100, from OpenStreetMap building footprints. Each extra building counts as one household unless OpenStreetMap gives its number of flats, so apartment buildings without that count make the total low. Extra buildings are reached when the coast moves past them at the area's rate (cliff areas use the typical gap between the waterline and the cliff edge from the listed homes).
- **Property tax:** 1% of the value of homes lost (extra buildings from OpenStreetMap use the typical listed home value, an estimate), California's base rate under Proposition 13, shared by the county, city, schools and special districts. The city's share uses the statewide average for cities of about 20%. Market values are used, so this is an upper limit.
- **Beach lost:** the year the beach in front of a wall disappears, and the yearly beach visits affected.

## How we checked it

- **Matches the City of Pacifica's 2018 study:** armoring favored at Esplanade, retreat favored over armoring at Beach Boulevard.
- **Matches what happened at Broad Beach:** homeowners built a rock revetment, the tool's answer.
- **Backtest of the erosion rate:** with the rate published before 1998 (1.5–2 ft/yr), the Esplanade coast would have been predicted to move about 30 ft by 2016. It actually moved 33–104 ft, about twice as far. That is why the tool uses the most recent measured rates, and includes an "erosion 2x faster" test.
- **Backtest of the distance:** the apartments at 310 Esplanade were condemned in January 2016 (320 and 330 next door in 2010) when the cliff edge was about 38 ft away but the waterline was still about 220 ft away. Measuring to the waterline would have predicted the loss about 30 years late, so cliff-top homes are measured to the cliff edge.
- **Backtest on real losses** (`tools/backtest_sites.py`, results in `results/backtest_sites.md`): pretending it was 1998, the USGS cliff map and historic retreat rate predicted the loss of four Isla Vista buildings on Del Playa Drive 13–72 years late (median 30). Measuring to the waterline instead was later still (median 64 years). The main reason: distances are measured to the parcel's point, not the building's ocean-facing wall, and the county red-tags a building before the edge reaches it. Pacifica and Gleason Beach couldn't be tested because the 1998/2002 cliff map has gaps there. So the tool now measures cliff-top homes from the building's ocean-facing wall (OpenStreetMap outline) and counts a home lost once the edge is within 10 ft (Santa Barbara County red-tags at 5 ft; Pacifica condemned 310 Esplanade at ~38 ft). Rerun with that fix, the median error fell from 30 to 13 years late.
- **Backtest with the 1998 lidar** (`tools/lidar_backtest.py`, results in `results/lidar_backtest.md`): the USGS cliff map turned out to be the main problem. Finding each building's 1998 cliff edge in the April 1998 NASA/NOAA/USGS laser survey with the tool's own edge finder (instead of the USGS map) scored 8 of 16 documented losses, including Pacifica's 310–330 and 532 Esplanade. The median error was 5 years *early*, the typical miss about 12 years either way, and 3 of 8 were within 10 years. A 10 ft setback made predictions earlier without making the typical miss smaller, so the tool doesn't use one (it counts a home lost when the edge reaches its ocean-facing wall). One Isla Vista building was 125 years late: its measured retreat rate is only 0.3 ft/yr, so small distance errors become huge time errors. The other 8 couldn't be scored: Gleason Beach, Big Lagoon and Albion are outside the 1998 survey; 1112 Palmetto has no USGS cliff retreat rate nearby; and no cliff was found at 6 Alcatraz Ave. Caveats: eight buildings is a small sample; the 1998 survey is sparse (about one laser point per 4 m²), so edges are only located to within a few meters; and no building outlines were available for these sites, so the wall offset wasn't tested. Read loss years as about ±10–15 years, not as early or late.

## Limitations

- Erosion is treated as steady. Real cliffs fail in sudden episodes during storms and El Niño winters, so dates are estimates within several years.
- **Flooding and storm surge are not modeled**, only the coast moving inland.
- With measured rates, sea-level rise is represented by speeding up today's erosion. The CoSMoS-COAST option uses a physical model instead, but as a steady average from 2020 to 2100, so it understates late-century erosion and overstates early erosion when sea-level rise accelerates.
- Home values for the test areas are public market estimates (apartments use an income approach). Homes found from LA County records use assessed values, which are often far below market value for long-owned homes, so losses look smaller.
- Unit costs come from the City of Pacifica's 2018 study (Northern California) and one Malibu sand project. Local costs can differ a lot.
- Permitting, legal limits on armoring, and funding availability are not modeled, but they often decide what is possible.
- Costs (the cheapest option) count only the listed homes, whose values are known. The household and tax counts in "Who's affected" cover every building along the stretch, so costs can understate losses where many unlisted homes are reached.
- Address locations can sit tens of feet from buildings, which shifts distances. Measure cliff-edge distances in Google Maps for important buildings.

## Data sources

- Projected 2100 shorelines: Vitousek, Vos, Splinter, O'Neill, Foxgrover, Hayden, Barnard & Erikson (2023), *Projections of shoreline change for California due to 21st century sea-level rise*, U.S. Geological Survey, [doi:10.5066/P9CJMB2H](https://doi.org/10.5066/P9CJMB2H)
- Shorelines and change rates: Barnard, Smith & Foxgrover (2020), *California shorelines and shoreline change data, 1998–2016*, U.S. Geological Survey, [doi:10.5066/P91QSGXF](https://doi.org/10.5066/P91QSGXF)
- Unit costs and exposed assets: City of Pacifica, *Sea-Level Rise Vulnerability Assessment* and *Adaptation Plan* (Environmental Science Associates, 2018)
- Historical bluff retreat at Pacifica: Hapke et al., *Sea-cliff erosion at Pacifica, California, caused by 1997–98 El Niño storms*, [USGS](https://pubs.usgs.gov/publication/70033640)
- Value of a beach visit ($39.49 per person per day, 2015 dollars): California Coastal Commission, [*Improved Valuation of Impacts to Recreation*](https://documents.coastal.ca.gov/assets/ecology/BeachValuationNOAADeliverableSubmitted_092815.pdf) (2015)
- Property tax rules and city share: Legislative Analyst's Office, [*Common Claims About Proposition 13*](https://lao.ca.gov/publications/report/3497) (2016)
- Sand project cost: Broad Beach, Malibu (~$31M), news coverage
- Property values: Realtor.com estimates; apartment rents and sizes from LoopNet listings
- Home records for new areas in Los Angeles County: LA County Assessor parcel map (public map service), assessed land and building values, building size and housing units
- Every building along the coast: OpenStreetMap building footprints (© OpenStreetMap contributors), via the Overpass service
- Address lookup: ArcGIS World Geocoder, with OpenStreetMap as a backup

## How to cite

Brandau, B. (2026). *Coastal Erosion Decision Tool* [software]. https://coastal-erosion-tool.streamlit.app

The code is open source under the MIT License. See the GitHub repository for the full code, tests and data.

## Cliff edges anywhere in California

For homes on a bluff, the threat is the cliff edge, not the waterline. When homes are found or measured,
the tool looks for a cliff edge between each home and the water in USGS's statewide cliff map
(Hapke & Reid, Open-File Report 2007-1112: cliff edges traced from 1998–2002 lidar, with retreat rates
measured since the 1930s every 20 m). It moves the edge forward to today at that stretch's retreat rate,
and uses the cliff retreat rate for the home. Homes with no mapped cliff in front of them, or a gap in
the map, keep the shoreline distance. A hand-measured cliff distance always wins.
Limits: the edges are 1998–2002, so today's position is estimated; long-term average rates miss
sudden collapses and the effect of walls built since.

**Update: bluff tops from lidar.** The 1998–2002 cliff map has gaps, often where cliffs are already
armored (Esplanade in Pacifica, much of Capitola). So the tool now finds the bluff top itself: it reads
the ground height every 2 m (USGS 3D Elevation Program lidar, bare earth) along a line from each home to
the nearest point on the shoreline, and takes the first point where the ground drops away at 27° or more
with at least 4 m of drop below it. Checked against a hand measurement: 539 Esplanade, 138 ft from lidar
vs 139 ft measured in Google Maps. The old cliff map is the backup, and USGS's measured cliff retreat rate
for the nearest stretch (within 300 m) is used for the home. Distances are from the home's map point
(parcel center or address lookup), so a misplaced address gives a wrong distance.

**What waiting leaves out.** The cost of waiting counts homes, demolition, streets and pipes, and storm
repairs to an existing wall. It doesn't count emergency demolitions when a bluff fails suddenly,
temporary housing for displaced residents, or the disruption of losing several homes at once, because
there's no reliable public figure for them. So when waiting and another option are close (within 10%),
the tool says so: the uncounted costs would favor acting earlier.

## Existing seawalls and revetments

When homes are found or measured, the tool checks the California Coastal Commission's statewide coastal
armoring inventory (published by the California Natural Resources Agency) for a seawall, revetment or
other armoring between each home and the water, and shows it in the table ("Wall in front"). Where most
homes are protected, erosion is set to start when the armoring is assumed to fail: 20 years from now,
the same life the tool uses for new walls. The inventory doesn't record age, so this is an assumption to
change if the wall's age or condition is known; the what-if tests also try earlier and later failure.
Measured erosion rates behind armoring are low partly because the armoring holds the coast in place.
