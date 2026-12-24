"""Check what the cliff finder sees at a beach: prints each building's elevation profile toward the water
and what find_edge makes of it. Writes results/diagnose_cliffs.txt. Needs internet (runs on GitHub)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import geopandas as gpd   # noqa: E402

import bluff      # noqa: E402
import buildings  # noqa: E402
import geo        # noqa: E402

PLACES = [('Saint Malo Beach, Oceanside, CA', 300)]   # (place, box half-width in m)

if __name__ == '__main__':
    regions = geo.load_shorelines(os.path.join(ROOT, 'shorelines'))
    out = []
    for place, half in PLACES:
        where = geo.geocode(place)
        out.append(f'# {place}: {where}')
        if not where:
            continue
        pad = half / 100000
        found = buildings.fetch(where[1] - pad, where[0] - pad, where[1] + pad, where[0] + pad)
        found['shore_m'] = [geo.to_ca(r.lon, r.lat).distance(min(regions, key=lambda g: geo.to_ca(r.lon, r.lat).distance(g[2]))[2])
                            for r in found.itertuples()]
        for r in found.sort_values('shore_m').head(12).itertuples():
            line = bluff.profile_line(regions, r.lon, r.lat)
            d = [i * bluff.STEP_M for i in range(int(line.length // bluff.STEP_M) + 1)]
            pts = gpd.GeoSeries([line.interpolate(x) for x in d], crs=bluff.CA_CRS).to_crs(4326)
            h = bluff.elevations([(p.x, p.y) for p in pts])
            edge = bluff.find_edge(d, h)
            out.append(f'\n{r.address or "(no address)"} {r.lat:.5f},{r.lon:.5f} kind={r.kind} '
                       f'shore={r.shore_m:.0f} m  edge={edge}')
            out.append('  m: ' + ' '.join(f'{x}:{"-" if y is None else round(y, 1)}' for x, y in zip(d, h)))
    os.makedirs(os.path.join(ROOT, 'results'), exist_ok=True)
    with open(os.path.join(ROOT, 'results', 'diagnose_cliffs.txt'), 'w') as f:
        f.write('\n'.join(out) + '\n')
    print('\n'.join(out))
