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
if sys.argv[1].startswith('street:'):          # street:Broad Beach Rd,Malibu -> every LA County parcel on it
    import parcels
    street, city = sys.argv[1][7:].split(',')
    homes = parcels.homes_on_street(street, city)
    for h in homes:
        if shore(h['Lon'], h['Lat']) <= 400:
            rows.append({'Name': h['Name'], 'Lon': h['Lon'], 'Lat': h['Lat'], 'Erosion rate (ft/yr)': None})
    sys.argv = sys.argv[:1]
for address in sys.argv[1:]:
    spot = geo.geocode(address)
    if spot:
        rows.append({'Name': address, 'Lon': spot[0], 'Lat': spot[1], 'Erosion rate (ft/yr)': None})
start = time.time()
filled, n = geo.fill_cliffs(pd.DataFrame(rows), regions, data)
print(f'fill_cliffs: {n} of {len(rows)} on a bluff in {time.time() - start:.1f}s')
print(filled[['Name', 'Distance to cliff edge (ft)', 'Erosion rate (ft/yr)']].to_string())
filled = filled[filled['Distance to cliff edge (ft)'].notna()].head(8)   # profiles only for the bluff ones

import bluff  # noqa: E402

for _, row in filled.iterrows():   # the ground profile behind each answer, for checking by eye
    line = bluff.profile_line(regions, row['Lon'], row['Lat'])
    distances = [i * bluff.STEP_M for i in range(int(line.length // bluff.STEP_M) + 1)]
    points = geo.gpd.GeoSeries([line.interpolate(d) for d in distances], crs=bluff.CA_CRS).to_crs(4326)
    heights = bluff.elevations([(p.x, p.y) for p in points])
    print(f"{row['Name']}: shoreline {shore(row['Lon'], row['Lat']):.0f} ft; profile (m: height):",
          ', '.join(f'{d}:{h:.1f}' if h is not None else f'{d}:-' for d, h in zip(distances, heights)))

import armor  # noqa: E402

placed = pd.DataFrame(rows)
if not placed.empty:
    pad = 0.003
    walls = armor.fetch(placed['Lon'].min() - pad, placed['Lat'].min() - pad,
                        placed['Lon'].max() + pad, placed['Lat'].max() + pad)
    print(f'armoring lines in the area: {len(walls)}')
    for _, row in placed.iterrows():
        print(f"  {row['Name']}: {armor.protecting(walls, regions, row['Lon'], row['Lat'])}")
