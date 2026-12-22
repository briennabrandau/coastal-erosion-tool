"""Backtest on real losses: would the tool's method have predicted when these buildings were lost?

For each building that was condemned, red-tagged or demolished because of cliff erosion, this pretends
it is the year of the USGS cliff map (1998 or 2002), before the loss, and uses only what was known then:
  - the distance from the building to the mapped cliff edge, and
  - the long-term cliff retreat rate USGS measured there (1930s to 1998/2002).
Predicted year lost = map year + distance / rate, the same arithmetic the tool uses. It also shows what
measuring to the waterline instead would have predicted, with the same rate.

Buildings are placed at their parcel's point on the California parcel map, the same as Find homes does.
Needs internet (the parcel map). Run: python tools/backtest_sites.py   (writes results/backtest_sites.md)
"""
import os
import sys

import pandas as pd
from shapely.ops import nearest_points

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buildings  # noqa: E402
import cliffs     # noqa: E402
import engine     # noqa: E402
import geo        # noqa: E402
import parcels    # noqa: E402

FT_PER_M = 3.28084
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# number, street, city, county, year lost, what happened, source
SITES = [
    ('310', 'Esplanade Ave', 'Pacifica', 'San Mateo', 2016,
     'Apartment building yellow-tagged as uninhabitable (Jan 25, 2016), later demolished',
     'https://nbcbayarea.com/news/local/pacifica-residents-fight-evacuation-geologists-say-crumbling-cliffs-are-clear-danger/142520'),
    ('320', 'Esplanade Ave', 'Pacifica', 'San Mateo', 2010,
     'Apartment building evacuated and red-tagged (2010), demolished 2016',
     'https://cityofpacifica.org/home/showpublisheddocument/8176/637868463264830000'),
    ('330', 'Esplanade Ave', 'Pacifica', 'San Mateo', 2010,
     'Apartment building evacuated and red-tagged (2010), demolished 2016',
     'https://cityofpacifica.org/home/showpublisheddocument/8176/637868463264830000'),
    ('6015', 'Highway 1', 'Bodega Bay', 'Sonoma', 2014,
     'House demolished under an emergency permit (Gleason Beach)',
     'https://permitsonoma.org/residentialdemolitionandroadclosureat6015and6033highway1bodegabay'),
    ('6033', 'Highway 1', 'Bodega Bay', 'Sonoma', 2014,
     'House demolished (Gleason Beach)',
     'https://permitsonoma.org/residentialdemolitionandroadclosureat6015and6033highway1bodegabay'),
    ('6741', 'Del Playa Dr', 'Isla Vista', 'Santa Barbara', 2004,
     'County deemed the oceanside building unsafe; tenants evicted',
     'https://dailynexus.com/2004-10-15/county-experts-face-off-at-dp-appeals-hearing/'),
    ('6745', 'Del Playa Dr', 'Isla Vista', 'Santa Barbara', 2004,
     'County deemed the oceanside building unsafe; tenants evicted',
     'https://dailynexus.com/2004-10-15/county-experts-face-off-at-dp-appeals-hearing/'),
    ('6757', 'Del Playa Dr', 'Isla Vista', 'Santa Barbara', 2004,
     'County deemed the oceanside building unsafe; tenants evicted (later red-tagged again, 2017)',
     'https://dailynexus.com/2004-10-15/county-experts-face-off-at-dp-appeals-hearing/'),
    ('6653', 'Del Playa Dr', 'Isla Vista', 'Santa Barbara', 2017,
     'Bluff collapse; four ocean-facing units red-tagged for demolition',
     'https://dailynexus.com/?p=75245'),
    ('532', 'Esplanade Ave', 'Pacifica', 'San Mateo', 2015,
     'January 2015 storms took ~20 ft of the backyard and forced the owners out; house yellow/red-tagged, '
     'demolished Jan 2018',
     'https://www.ktvu.com/news/pacifica-family-must-demolish-home-because-of-cliff-erosion'),
    ('1112', 'Palmetto Ave', 'Pacifica', 'San Mateo', 2016,
     'Bluff failed under the house in the January 2016 storms (emergency permit); by 2019 its basement and '
     'patio overhung the edge and partly collapsed',
     'https://documents.coastal.ca.gov/reports/2020/2/W7/W7-2-2020.pdf'),
    ('268', 'Roundhouse Creek Rd', 'Trinidad', 'Humboldt', 1999,
     'House relocated under an emergency permit, January 1999 (Big Lagoon)',
     'https://documents.coastal.ca.gov/reports/2014/2/W15b-2-2014.pdf'),
    ('176', 'Roundhouse Creek Rd', 'Trinidad', 'Humboldt', 1999,
     'House relocated under an emergency permit, September 1999 (Big Lagoon)',
     'https://documents.coastal.ca.gov/reports/2014/2/W15b-2-2014.pdf'),
    ('294', 'Roundhouse Creek Rd', 'Trinidad', 'Humboldt', 2003,
     'House relocated under an emergency permit, 2003 (Big Lagoon)',
     'https://documents.coastal.ca.gov/reports/2014/2/W15b-2-2014.pdf'),
    ('34301', 'Pacific Reefs Rd', 'Albion', 'Mendocino', 2023,
     'About 22 ft of bluff failed out to the foundation (March 2023); emergency permit to move the house',
     'https://mendocinocounty.gov/home/showpublisheddocument/60133/638283954133570000'),
    ('6', 'Alcatraz Ave', 'Half Moon Bay', 'San Mateo', 2017,
     'State Parks ranger house on the Miramar bluff declared unsafe and uninhabitable from bluff erosion; '
     'demolished 2017',
     'https://ceqanet.lci.ca.gov/2017038497'),
]

# Points taken from the source itself, used when the parcel map doesn't have the address
KNOWN_POINTS = {
    ('34301', 'Pacific Reefs Rd'): (-123.774499, 39.212630),   # the geotechnical report's vicinity map
}


def _saved_points():
    """Parcel-map points found on earlier runs (tools/site_points.csv), so a slow parcel map can't
    push a building onto a less accurate address-search point."""
    path = os.path.join(ROOT, 'tools', 'site_points.csv')
    if not os.path.exists(path):
        return {}
    table = pd.read_csv(path, dtype={'number': str})
    return {(r.number, r.street): (r.lon, r.lat) for r in table.itertuples()}


SAVED_POINTS = _saved_points()

# Highway addresses are written many ways on the parcel map
STREET_SPELLINGS = {'Highway 1': ['Highway 1', 'Hwy 1', 'State Highway 1', 'Coast Highway', 'Shoreline Highway']}


def locate(number, street, city, county):
    """The parcel point for an address on the statewide parcel map, else a geocoded point."""
    if (number, street) in KNOWN_POINTS:
        return (*KNOWN_POINTS[(number, street)], 'source document')
    saved = SAVED_POINTS.get((number, street))
    if saved:
        return (*saved, 'parcel map (saved)')
    for attempt in range(3):          # the parcel map is slow and sometimes times out: ask again
        failed = False
        for spelling in STREET_SPELLINGS.get(street, [street]):
            try:
                for home in parcels.homes_statewide(spelling, city, county) or []:
                    if home['Name'].split()[:1] == [number]:
                        return home['Lon'], home['Lat'], 'parcel map'
            except Exception as e:
                failed = True
                print(f'  parcel map failed for {number} {spelling}: {e}')
        if not failed:                # it answered, and the address isn't there
            break
    found = geo.geocode(f'{number} {street}, {city}, CA')
    return (*found, 'address search') if found else (None, None, None)


def backtest(site, cliff_data, regions):
    number, street, city, county, lost, what, source = site
    lon, lat, placed = locate(number, street, city, county)
    row = {'Building': f'{number} {street}, {city}', 'Actually lost': lost, 'What happened': what,
           'Placed by': placed, 'Source': source}
    if lon is None:
        return {**row, 'Note': 'could not find the address'}
    home = geo.to_ca(lon, lat)
    edge, edge_m = cliffs.nearest(cliff_data['edge'], home, cliffs.MAX_EDGE_M)
    if edge is None:
        return {**row, 'Note': 'no mapped cliff edge within 100 m'}
    on_edge = nearest_points(edge.geometry, home)[0]
    line, _ = cliffs.nearest(cliff_data['rate'], on_edge, 300)
    rate_ft = max(-float(line['EPR']), 0.0) * FT_PER_M if line is not None else 0.0
    map_year = int(edge['year'])
    edge_ft = edge_m * FT_PER_M
    region = min(regions, key=lambda r: home.distance(r[1]))
    water_ft = home.distance(region[1]) * FT_PER_M   # the older (1998/2002) waterline
    row.update({'Map year': map_year, 'Cliff edge then (ft)': round(edge_ft),
                'Waterline then (ft)': round(water_ft), 'USGS rate (ft/yr)': round(rate_ft, 2)})
    if edge_ft >= water_ft:   # the same check the tool makes: a real cliff edge is between home and water
        return {**row, 'Note': 'the nearest mapped cliff edge is farther than the water: a gap in the map'}
    if rate_ft <= 0:
        return {**row, 'Note': 'no measured retreat here'}
    by_edge = round(map_year + edge_ft / rate_ft)
    by_water = round(map_year + water_ft / rate_ft)
    # The fix: measure from the building's ocean-facing wall, and count it lost at the setback
    try:
        outlines = buildings.footprints(lat - 0.0005, lon - 0.0005, lat + 0.0005, lon + 0.0005)
        print(f'  {len(outlines)} building outlines nearby')
    except Exception as e:
        print(f'  building outlines unavailable: {e}')
        outlines = None
    wall_ft = geo.wall_offset_ft(regions, lon, lat, outlines)
    setback = engine.DEFAULTS['cliff_setback_ft']
    by_wall = round(map_year + max(edge_ft - wall_ft - setback, 0) / rate_ft)
    return {**row, 'Predicted (cliff edge)': by_edge, 'Error (years)': by_edge - lost,
            'Predicted (waterline)': by_water, 'Waterline error (years)': by_water - lost,
            'Wall past point (ft)': round(wall_ft), 'Predicted (wall + setback)': by_wall,
            'Fixed error (years)': by_wall - lost,
            'Outlines nearby': None if outlines is None else len(outlines)}


def report(table):
    tested = table.dropna(subset=['Error (years)']) if 'Error (years)' in table else table.iloc[0:0]
    lines = ['# Backtest on real losses', '',
             'Pretend it is 1998 or 2002 (the year of the USGS cliff map), before each loss, and predict '
             'when the cliff edge reaches the building from its distance and the historic retreat rate. '
             'A positive error means the prediction was late. "Wall + setback" is the tool now: distance '
             "from the building's ocean-facing wall (today's OpenStreetMap outline; some of these buildings "
             'have since been cut back, so this still leans late), counted lost 10 ft before the edge '
             'arrives. Made by `tools/backtest_sites.py`.', '']
    if len(tested):
        err, werr = tested['Error (years)'], tested['Waterline error (years)']
        places = tested['Building'].str.split(', ').str[-1].nunique()
        lines += [f'**{len(tested)} building{"s" * (len(tested) != 1)} in {places} '
                  f'place{"s" * (places != 1)}.** Measuring to the cliff edge: median error {err.median():+.0f} years '
                  f'(middle half {err.quantile(.25):+.0f} to {err.quantile(.75):+.0f}); within 10 years for '
                  f'{(err.abs() <= 10).sum()} of {len(tested)}. Measuring to the waterline: median error '
                  f'{werr.median():+.0f} years.', '']
        if 'Fixed error (years)' in tested:
            fixed = tested['Fixed error (years)']
            lines += [f'**With the fix** (wall + setback): median error {fixed.median():+.0f} years '
                      f'(middle half {fixed.quantile(.25):+.0f} to {fixed.quantile(.75):+.0f}); within 10 years '
                      f'for {(fixed.abs() <= 10).sum()} of {len(tested)}.', '']
    cols = ['Building', 'Actually lost', 'Map year', 'Cliff edge then (ft)', 'USGS rate (ft/yr)',
            'Predicted (cliff edge)', 'Error (years)', 'Waterline then (ft)', 'Predicted (waterline)',
            'Waterline error (years)', 'Wall past point (ft)', 'Predicted (wall + setback)',
            'Fixed error (years)', 'Placed by', 'Note']
    shown = table[[c for c in cols if c in table]]
    lines += [shown.to_markdown(index=False), '', '## Sources', '']
    lines += [f'- {r["Building"]}: {r["What happened"]} ({r["Actually lost"]}). {r["Source"]}'
              for _, r in table.iterrows()]
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    cliff_data = cliffs.load(os.path.join(ROOT, 'cliffs'))
    regions = geo.load_shorelines(os.path.join(ROOT, 'shorelines'))
    rows = []
    for site in SITES:
        print('Testing', site[0], site[1], site[2])
        rows.append(backtest(site, cliff_data, regions))
    table = pd.DataFrame(rows)
    os.makedirs(os.path.join(ROOT, 'results'), exist_ok=True)
    table.to_csv(os.path.join(ROOT, 'results', 'backtest_sites.csv'), index=False)
    text = report(table)
    with open(os.path.join(ROOT, 'results', 'backtest_sites.md'), 'w') as f:
        f.write(text)
    print(text)
