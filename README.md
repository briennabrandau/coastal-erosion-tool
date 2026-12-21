# California Coastal Erosion Decision Tool

Helps a California coastal community decide whether to **wait, build a rock revetment, build a concrete seawall, or plan a managed retreat**, and when to start, by comparing what each option costs from 2026 to 2100 in today's dollars.

## How it works

1. **Describe a stretch of coast** in a spreadsheet (copy `areas/BLANK_Area_Template.xlsx`): home addresses and values, plus a few local numbers like the length of the beach.
2. **Measure** (`geo.py`): each address is looked up on a map and measured against USGS shorelines from 1998/2002 and 2016, giving its distance from the shore and how fast the coast is moving at that home. On bluffs, add each building's distance to the cliff edge if you can; it's far more accurate (see the backtest below). Each home uses its own erosion rate; a blank, zero or negative rate falls back to the area's rate.
   - **Armored areas** (behind a seawall or revetment): leave the per-home rates blank. The wall holds the waterline in place, so measured rates don't show how fast erosion would go if the wall failed. Use the area rate as an "if the wall fails" rate and set `erosion_starts` to the year the wall is expected to fail.
3. **Cost the options** (`engine.py`): for every year to 2100, the engine adds up
   - **Waiting:** homes, streets and pipes lost as erosion reaches them, plus storm repairs to any old seawall
   - **Rock revetment / concrete seawall:** building and rebuilding the wall every 20 years, plus the beach lost in front of it
   - **Managed retreat:** buying out homes 10 years before erosion arrives, moving the street and pipes, removing old armor
   - **Beach nourishment (adding sand):** refilling the beach every 7 years (sooner if erosion speeds up), which holds the shoreline and keeps the beach. Default cost is an estimate from Broad Beach's ~$31M project.

   Each year's cost is converted to today's dollars (3% discount rate) and summed.
4. **Plan:** a timeline (start monitoring, start planning, act, first loss), a warning sign to watch for (how close the cliff edge or shoreline can get before acting), and the best **phased plan**: add sand until a switch year, then wait, retreat or armor.
5. **Who's affected:** households displaced (and how many are in apartment buildings, so likely renters), property tax base lost (1% of value), and when walls would remove the public beach.
6. **Map:** each home colored by when erosion reaches it, with the 1998/2002 and 2016 shorelines and projected 2050 and 2100 shorelines.
7. **Recommend:** the cheapest action (armor or retreat), whether it beats waiting, and the year to start planning. A sensitivity test shows which assumptions would change the answer.

## Use it

- **Web app:** `streamlit run app.py`. The home page explains the tool; **Get started** opens it on Broad Beach (Malibu) with an optional walkthrough. Every assumption is a slider, and **Your own area** lets you type in addresses and values and measure them on the page, no spreadsheet needed.
- **Spreadsheets** (`areas/`): the three test areas, plus a blank template for working in Python or Colab. `validate.py` checks one and explains any problems.
- **Tests:** `python -m pytest tests`
- **Backtest:** `python backtest.py`
- **Staying awake:** Streamlit Community Cloud puts the app to sleep after about 12 hours without visitors. A GitHub Action (`keep_awake.yml`) opens it every 6 hours, clicking the wake-up button if needed, so visitors don't wait for it to start.

## How accurate is it? (backtest)

Pretend it's 1998. The best published erosion rate for the Esplanade bluffs was **1.5–2 ft/yr** (146-year average, USGS). Using that, you'd have predicted the coast would move about 27–36 ft by 2016. The USGS shorelines show it actually moved **33–104 ft** at the 15 Esplanade homes: a median of **1.8x to 2.4x** as far as predicted.

What this means:
- Old long-term averages (including the 1.5–2.4 ft/yr in the city's 2018 study) **understate** recent erosion. That's why this tool uses the most recent measured rates.
- Erosion comes in bursts (the 1998 and 2016 El Niño winters), so treat every year as an estimate. The sensitivity test includes **"Erosion 2x faster"** for this reason.
- **Cliff edge vs. waterline:** at 310 Esplanade (condemned in 2016), the building sat about **38 ft from the cliff edge** but **~220 ft from the waterline**. Measuring to the waterline, even a perfect erosion rate would have predicted loss around 2047, about 30 years late. So for bluff-top homes, fill in **Distance to cliff edge (ft)** (measured in Google Maps from the building to the cliff edge). When it's filled in, the tool uses it instead of the shoreline distance, counting from today. The same goes for the street: the optional `street_cliff_distance_ft` setting.
- **Effect at Esplanade:** with cliff-edge distances, The Bluffs is reached around 2034 and the front of OceanAire around 2037 (instead of 2041 and 2084), and the answer changes from "wait and monitor" to **rock revetment, start planning now**. It holds in 10 of 11 sensitivity tests.

## Files

| File | What it does |
|---|---|
| `app.py` | The web app (home page, tool, sliders, demo) |
| `style.css`, `assets/` | The web app's look: colors, layout, ocean photo, fonts (Sora and Inter, free under the SIL Open Font License) |
| `.streamlit/config.toml` | Dark theme for the app's built-in controls |
| `engine.py` | The cost model: loads an area, runs the comparison, recommendation, losses by decade, sensitivity test |
| `validate.py` | Checks a spreadsheet before it runs and explains any problems in plain language |
| `report.py` | Charts and the downloadable one-page report |
| `mapview.py` | The map |
| `cosmos.py`, `cosmos/` | Projected 2100 shorelines from USGS CoSMoS-COAST (Case 3), used for the "Projected" erosion-rate options |
| `buildings.py` | Counts every building along the coast that erosion reaches by 2100 (OpenStreetMap) |
| `parcels.py` | Finds homes, values, sizes and housing units in Los Angeles County's public parcel records |
| `METHODS.md` | Methods, default values, checks, limitations and sources (also shown on the site's Methods page) |
| `LICENSE`, `CITATION.cff` | Open-source license (MIT) and how to cite the tool |
| `backtest.py` | Tests the erosion-rate assumption against what happened 1998–2016 |
| `geo.py` | Address lookup and shoreline measuring for the whole California coast |
| `areas/` | One spreadsheet per stretch of coast, plus a blank template |
| `shorelines/` | USGS shoreline files, one folder per region and year (e.g. `CenCal_1998_shoreline/`) |
| `tests/` | Automatic checks that the math and known results haven't changed |

## Test areas

| Area | Recommendation | Real-world check |
|---|---|---|
| Esplanade, Pacifica | Rock revetment, start planning now (cheaper than waiting from 2034) | City's 2018 study also favored armoring here, and the city is now armoring the bluff at 310–330 Esplanade |
| Beach Blvd, Pacifica | Wait and monitor; managed retreat as fallback, plan by 2039 | City's 2018 study also favored retreat over armoring here |
| Broad Beach, Malibu | Rock revetment, plan by 2032 | Homeowners built a rock revetment |

## Data sources

- Shorelines: Barnard, Smith & Foxgrover (2020), *California shorelines and shoreline change data, 1998–2016*, USGS, https://doi.org/10.5066/P91QSGXF
- Unit costs, sea-level scenarios and exposed assets: City of Pacifica, *Sea-Level Rise Vulnerability Assessment* and *Adaptation Plan* (ESA, 2018)
- Property values: Realtor.com estimates (see each area's Source column)
- Historical bluff retreat rate: Hapke et al., *Sea-cliff erosion at Pacifica, California, caused by 1997–98 El Niño storms*, USGS publication 70033640
- Address lookup: ArcGIS World Geocoder, with OpenStreetMap as a backup

## Home values outside Los Angeles County

LA County publishes assessed values, so homes there fill in automatically. Elsewhere, "Find homes"
fills values in automatically from:

1. **RentCast market estimates**, one per home, when a RentCast API key is saved. In Streamlit Cloud,
   open the app's **Settings → Secrets** and add `RENTCAST_API_KEY = "your-key"`. The free plan allows
   50 lookups a month; each home is looked up once and remembered, and one search looks up at most 60.
2. **Houses: Zillow's low, middle and high typical values for the ZIP code**, with each house placed along them by its size (building outline on OpenStreetMap × floors, or lot size). The files are saved monthly in `data/` by a GitHub Action.
3. **Zillow's typical value for the ZIP code** (house or condo), scaled by lot size, for anything still blank.
   Free, no key needed.

Any value can still be edited in the table, or pasted from a real estate page.
