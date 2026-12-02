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
    import bluff
    line = bluff.profile_line(regions, lon, lat)
    distances = [i * bluff.STEP_M for i in range(int(line.length // bluff.STEP_M) + 1)]
    pts = geo.gpd.GeoSeries([line.interpolate(d) for d in distances], crs=bluff.CA_CRS).to_crs(4326)
    heights = bluff.elevations([(p.x, p.y) for p in pts])
    print('   profile (m from home: height m):',
          ', '.join(f'{d}:{h:.1f}' if h is not None else f'{d}:-' for d, h in list(zip(distances, heights))[::3]))
    print('   elevation method:', bluff.find_edge(distances, heights), '->', bluff.cliff_from_elevation(regions, lon, lat))
