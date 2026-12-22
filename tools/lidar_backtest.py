"""Backtest with the 1998 lidar: find each lost building's cliff edge the way the tool does today.

The USGS cliff map has gaps (Pacifica's Esplanade, Gleason Beach). The April 1998 NASA/NOAA/USGS lidar
survey of the California coast (NOAA dataset 4, public on AWS) is the same kind of data the tool uses
now. So for each building this pretends it is April 1998 and:
  1. reads the 1998 laser points around it,
  2. walks a profile from the building toward the 1998 waterline and finds the cliff top with the
     tool's own edge finder (bluff.find_edge),
  3. predicts the year lost = 1998 + distance / the USGS historic retreat rate there, with and without
     the tool's setback and wall offset, and compares with when it was really lost.
Needs internet. Run: python tools/lidar_backtest.py   (writes results/lidar_backtest.md and .csv)
"""
import json
import os
import re
import sys
import tempfile
import time

import numpy as np
import pandas as pd
import requests
from pyproj import Transformer
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bluff           # noqa: E402
import buildings       # noqa: E402
import cliffs          # noqa: E402
import engine          # noqa: E402
import geo             # noqa: E402
from backtest_sites import SITES, locate   # noqa: E402

BUCKET = 'https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com'
PREFIX = 'laz/geoid18/4/'
SURVEY_YEAR = 1998
FT_PER_M = 3.28084
NEAR_M = 400          # read laser points this far around each building
RADIUS_M = 3.0        # a profile point's height is the median of the laser points this close to it
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def stac_items():
    """(file name, west, south, east, north) for every flight line in the survey."""
    names = []
    token = None
    while True:
        params = {'list-type': 2, 'prefix': PREFIX + 'stac/'}
        if token:
            params['continuation-token'] = token
        xml = requests.get(BUCKET, params=params, timeout=60).text
        names += re.findall(r'<Key>([^<]*\.json)</Key>', xml)
        found = re.search(r'<NextContinuationToken>(.*?)</NextContinuationToken>', xml)
        if not found:
            break
        token = found.group(1)
    items = []
    for name in names:
        try:
            item = requests.get(f'{BUCKET}/{name}', timeout=60).json()
        except Exception as e:
            print('  could not read', name, e)
            continue
        bbox = item.get('bbox') or _bbox_of(item.get('geometry'))
        if not bbox:
            if not items:
                print('No box in the first flight line; its keys:', list(item), json.dumps(item)[:1500])
            continue
        west, south, east, north = (bbox[0], bbox[1], bbox[3], bbox[4]) if len(bbox) == 6 else bbox
        items.append((name.split('/')[-1].replace('.json', ''), west, south, east, north))
    return items


def _bbox_of(geometry):
    """The (west, south, east, north) of a GeoJSON geometry, or None."""
    if not geometry or 'coordinates' not in geometry:
        return None
    flat = np.array(re.findall(r'-?\d+\.?\d*(?:e-?\d+)?', json.dumps(geometry['coordinates'])), float)
    xy = flat.reshape(-1, 2) if geometry.get('type') else None
    return [xy[:, 0].min(), xy[:, 1].min(), xy[:, 0].max(), xy[:, 1].max()] if xy is not None and len(xy) else None


class Survey:
    """The 1998 laser points, downloaded flight line by flight line as needed."""

    def __init__(self):
        for attempt in range(4):        # the bucket sometimes answers "slow down": wait and ask again
            self.items = stac_items()
            if self.items:
                break
            time.sleep(20 * (attempt + 1))
        self.folder = tempfile.mkdtemp()
        print(f'{len(self.items)} flight lines in the 1998 survey')

    def points(self, lon, lat):
        """Laser points within NEAR_M of a place, in California Albers meters: (x, y, z) arrays."""
        import laspy
        pad = NEAR_M / 90000
        to_ca = Transformer.from_crs(4326, 3310, always_xy=True)
        cx, cy = to_ca.transform(lon, lat)
        out = []
        for name, west, south, east, north in self.items:
            if not (west - pad <= lon <= east + pad and south - pad <= lat <= north + pad):
                continue
            path = os.path.join(self.folder, name)
            if not os.path.exists(path):
                with requests.get(f'{BUCKET}/{PREFIX}{name}', stream=True, timeout=300) as r:
                    r.raise_for_status()
                    with open(path, 'wb') as f:
                        for chunk in r.iter_content(1 << 20):
                            f.write(chunk)
            las = laspy.read(path)
            try:
                crs = las.header.parse_crs()
            except Exception:
                crs = None
            if crs is None or abs(float(las.header.mins[0])) <= 180:   # plain longitude/latitude
                crs = 4326
            else:
                crs = crs.to_2d()
            to_ca_here = Transformer.from_crs(crs, 3310, always_xy=True)
            x, y = to_ca_here.transform(np.asarray(las.x), np.asarray(las.y))
            keep = (np.abs(x - cx) <= NEAR_M) & (np.abs(y - cy) <= NEAR_M)
            if keep.any():
                out.append(np.column_stack([x[keep], y[keep], np.asarray(las.z)[keep]]))
        return clean(np.vstack(out)) if out else np.empty((0, 3))


def clean(points):
    """Drop stray laser returns (clouds, birds, sea spray, bad readings): anything outside a plausible
    coastal height, or far above or below its neighbors. A 1998 survey has a few of these per flight."""
    points = points[(points[:, 2] > -20) & (points[:, 2] < 200)]
    if len(points) < 20:
        return points
    _, near = cKDTree(points[:, :2]).query(points[:, :2], k=9)
    local = np.median(points[near[:, 1:], 2], axis=1)
    return points[np.abs(points[:, 2] - local) < 15]


PROFILES = []   # every profile walked, saved for checking by eye


def heights_from(points, label=''):
    """A fetch function for bluff.cliff_from_elevation that reads heights from these laser points."""
    if len(points) == 0:
        return lambda lonlats: [None] * len(lonlats)
    tree = cKDTree(points[:, :2])
    to_ca = Transformer.from_crs(4326, 3310, always_xy=True)

    def fetch(lonlats):
        xs, ys = to_ca.transform([p[0] for p in lonlats], [p[1] for p in lonlats])
        out = []
        for i, near in enumerate(tree.query_ball_point(np.column_stack([xs, ys]), RADIUS_M)):
            out.append(float(np.median(points[near, 2])) if near else None)
            PROFILES.append({'Building': label, 'Step': i, 'Height (m)': out[-1], 'Points': len(near)})
        return out
    return fetch


def backtest(site, survey, cliff_data, regions_1998):
    number, street, city, county, lost, what, source = site
    lon, lat, placed = locate(number, street, city, county)
    row = {'Building': f'{number} {street}, {city}', 'Actually lost': lost, 'Placed by': placed,
           'Lon': lon, 'Lat': lat}
    if lon is None:
        return {**row, 'Note': 'could not find the address'}
    points = survey.points(lon, lat)
    row['Laser points nearby'] = len(points)
    found = bluff.cliff_from_elevation(regions_1998, lon, lat, fetch=heights_from(points, row['Building']))
    if found is None:
        note = ('outside the 1998 survey' if len(points) == 0
                else 'no sea cliff found in the 1998 lidar (gaps, or no cliff)')
        return {**row, 'Note': note}
    edge_ft, height_ft = found
    rate_ft = cliffs.retreat_rate(cliff_data, lon, lat) if hasattr(cliffs, 'retreat_rate') else None
    row.update({'Cliff edge 1998 (ft)': edge_ft, 'Cliff height (ft)': height_ft,
                'USGS rate (ft/yr)': rate_ft})
    if not rate_ft:
        return {**row, 'Note': 'no USGS cliff retreat rate within 300 m (the tool would fall back to the '
                               'shoreline rate, which uses the 2016 shoreline, so it can\'t be backtested)'}
    try:
        outlines = buildings.footprints(lat - 0.0005, lon - 0.0005, lat + 0.0005, lon + 0.0005)
    except Exception:
        outlines = None
    wall_ft = geo.wall_offset_ft(regions_1998, lon, lat, outlines)
    setback = engine.DEFAULTS['cliff_setback_ft']
    raw = round(SURVEY_YEAR + edge_ft / rate_ft)
    with_setback = round(SURVEY_YEAR + max(edge_ft - setback, 0) / rate_ft)
    tool = round(SURVEY_YEAR + max(edge_ft - wall_ft - setback, 0) / rate_ft)
    return {**row, 'Wall past point (ft)': round(wall_ft), 'Outlines found': outlines is not None,
            'Predicted (edge only)': raw, 'Error, edge only': raw - lost,
            'Predicted (with setback)': with_setback, 'Error, with setback': with_setback - lost,
            'Predicted (tool now)': tool, 'Error, tool now': tool - lost}


def summary(errors, label):
    errors = errors.dropna()
    if errors.empty:
        return f'{label}: nothing could be tested.'
    return (f'{label}: median {errors.median():+.0f} years, typical miss {errors.abs().median():.0f} years '
            f'either way, middle half {errors.quantile(.25):+.0f} to {errors.quantile(.75):+.0f}; '
            f'within 10 years for {(errors.abs() <= 10).sum()} of {len(errors)}.')


if __name__ == '__main__':
    cliff_data = cliffs.load(os.path.join(ROOT, 'cliffs'))
    regions = geo.load_shorelines(os.path.join(ROOT, 'shorelines'))
    # The profile runs exactly as in the tool: from the home toward the 2016 shoreline. (Toward the older
    # waterline the beach was wider than the edge finder's "foot is near the water" check allows.)
    regions_1998 = regions
    survey = Survey()
    rows = []
    for site in SITES:
        print('Testing', site[0], site[1], site[2])
        try:
            rows.append(backtest(site, survey, cliff_data, regions_1998))
        except Exception as e:
            rows.append({'Building': f'{site[0]} {site[1]}, {site[2]}', 'Actually lost': site[4],
                         'Note': f'failed: {e}'})
        print('  ', json.dumps(rows[-1], default=str))
    table = pd.DataFrame(rows)
    os.makedirs(os.path.join(ROOT, 'results'), exist_ok=True)
    table.to_csv(os.path.join(ROOT, 'results', 'lidar_backtest.csv'), index=False)
    pd.DataFrame(PROFILES).to_csv(os.path.join(ROOT, 'results', 'lidar_profiles.csv'), index=False)
    lines = ['# Backtest with the 1998 lidar', '',
             'Pretend it is April 1998. Each building\'s distance to the cliff top is found in the 1998 '
             'NASA/NOAA/USGS lidar survey with the tool\'s own edge finder, then the year lost is predicted '
             'from the USGS historic retreat rate. Positive error = predicted late. '
             'Made by `tools/lidar_backtest.py`.', '']
    for column, label in [('Error, edge only', 'Edge only'), ('Error, with setback', 'With the 10 ft setback'),
                          ('Error, tool now', 'The tool now (setback + wall)')]:
        if column in table:
            lines += [f'- **{label}**: ' + summary(table[column], '').lstrip(': ')]
    lines += ['', table.drop(columns=['Lon', 'Lat'], errors='ignore').to_markdown(index=False)]
    with open(os.path.join(ROOT, 'results', 'lidar_backtest.md'), 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
