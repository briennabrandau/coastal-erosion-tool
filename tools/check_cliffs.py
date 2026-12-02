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
for address in sys.argv[1:]:
    spot = geo.geocode(address)
    if not spot:
        print(address, '-> not found')
        continue
    lon, lat = spot
    home = cliffs.to_ca(lon, lat)
    edge, edge_m = cliffs.nearest(data['edge'], home, 400)
    print(f'{address}: lon {lon:.6f} lat {lat:.6f}; shoreline {shore(lon, lat):.0f} ft; '
          f'nearest cliff edge {edge_m * 3.28084 if edge_m else None} ft; result {cliffs.cliff_at(data, lon, lat, shore)}')
