"""Checks the cliff map against real addresses: prints each home's shoreline distance and what the
cliff check finds (and why not). Usage: python tools/check_cliffs.py "4800 Opal Cliff Dr, Capitola, CA" ..."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cliffs  # noqa: E402
import geo  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = cliffs.load(os.path.join(ROOT, 'cliffs'))
regions = geo.load_shorelines(os.path.join(ROOT, 'shorelines'))
shore = lambda lon, lat: geo.measure(regions, lon, lat)[0]
import time

import pandas as pd

rows = []
for address in sys.argv[1:]:
    spot = geo.geocode(address)
    if spot:
        rows.append({'Name': address, 'Lon': spot[0], 'Lat': spot[1], 'Erosion rate (ft/yr)': None})
start = time.time()
filled, n = geo.fill_cliffs(pd.DataFrame(rows), regions, data)
print(f'fill_cliffs: {n} of {len(rows)} on a bluff in {time.time() - start:.1f}s')
print(filled[['Name', 'Distance to cliff edge (ft)', 'Erosion rate (ft/yr)']].to_string())
