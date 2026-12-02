"""Finds the cliff edge in front of a home from ground elevation (USGS 3D Elevation Program lidar).

The USGS cliff-edge map (cliffs.py) has gaps, often exactly where cliffs are already armored. This
works anywhere: it reads the ground height every 2 m along a line from the home to the nearest point
on the shoreline, and finds where the ground drops away steeply. That drop is the top of the bluff.
Elevations come from the national 3DEP service, which is free and covers California with lidar.
"""
import json

import geopandas as gpd
import requests
from shapely.geometry import LineString, Point
from shapely.ops import nearest_points

CA_CRS = 'EPSG:3310'
FT_PER_M = 3.28084
SERVICE = 'https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/getSamples'
STEP_M = 2            # distance between elevation readings
STEEP = 0.5           # a slope this steep (about 27 degrees) going down toward the water is a bluff face
MIN_DROP_M = 4        # ...if the ground below it is at least this much lower (smaller drops are dunes or yards)
FLAT = 0.15           # where the slope eases below this, the cliff face has ended (its foot)
BEACH_M = 6           # a sea cliff's foot is at beach level: within this height of the lowest point...
NEAR_WATER_M = 40     # ...and within this distance of the shoreline


EPQS = 'https://epqs.nationalmap.gov/v1/json'   # one point at a time; the backup service


def _samples(points_lonlat):
    """One batch from the 3DEP image service."""
    geometry = {'points': [list(p) for p in points_lonlat], 'spatialReference': {'wkid': 4326}}
    r = requests.post(SERVICE, timeout=30, data={
        'geometry': json.dumps(geometry), 'geometryType': 'esriGeometryMultipoint',
        'returnFirstValueOnly': 'true', 'interpolation': 'RSP_BilinearInterpolation', 'f': 'json'})
    r.raise_for_status()
    heights = [None] * len(points_lonlat)
    for sample in r.json().get('samples', []):
        try:
            heights[int(sample['locationId'])] = float(sample['value'])
        except (KeyError, ValueError, TypeError):
            pass
    return heights


def _point(lon, lat):
    """One point from the backup service."""
    try:
        r = requests.get(EPQS, params={'x': lon, 'y': lat, 'units': 'Meters', 'wkid': 4326}, timeout=20)
        value = float(r.json().get('value'))
        return value if value > -1000 else None
    except Exception:
        return None


def elevations(points_lonlat):
    """Ground height in meters at each (lon, lat), from USGS 3DEP. None where there's no data.
    Asks the image service in batches (retrying once), then the one-point service for any batch that fails."""
    from concurrent.futures import ThreadPoolExecutor
    heights = []
    for start in range(0, len(points_lonlat), 40):
        batch = points_lonlat[start:start + 40]
        result = None
        for _ in range(2):
            try:
                result = _samples(batch)
                break
            except Exception:
                continue
        if result is None:
            with ThreadPoolExecutor(8) as pool:
                result = list(pool.map(lambda p: _point(*p), batch))
        heights += result
    return heights


EXPORT = 'https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage'
GRID_M = 2            # size of one elevation cell when reading a whole area at once
MAX_CELLS = 3000      # per side, the most the service returns in one picture


def area_grid(west, south, east, north):
    """The ground height for a whole area in one request: a small elevation picture, read into memory.
    Returns a function that gives the height (m) at a list of (lon, lat) points, or None where outside
    or no data. Much faster than asking point by point for every home."""
    import io
    import math

    import numpy as np
    from PIL import Image
    from pyproj import Transformer
    to_web = Transformer.from_crs(4326, 3857, always_xy=True).transform
    x0, y0 = to_web(west, south)
    x1, y1 = to_web(east, north)
    cell = max(GRID_M, (x1 - x0) / MAX_CELLS, (y1 - y0) / MAX_CELLS)
    width, height = math.ceil((x1 - x0) / cell), math.ceil((y1 - y0) / cell)
    r = requests.get(EXPORT, timeout=60, params={
        'bbox': f'{x0},{y0},{x1},{y1}', 'bboxSR': 3857, 'imageSR': 3857, 'size': f'{width},{height}',
        'format': 'tiff', 'pixelType': 'F32', 'interpolation': 'RSP_BilinearInterpolation', 'f': 'image'})
    r.raise_for_status()
    grid = np.array(Image.open(io.BytesIO(r.content)), dtype='float32')
    rows, cols = grid.shape
    step_x, step_y = (x1 - x0) / cols, (y1 - y0) / rows

    def heights(points_lonlat):
        out = []
        for lon, lat in points_lonlat:
            x, y = to_web(lon, lat)
            col, row = int((x - x0) / step_x), int((y1 - y) / step_y)
            value = float(grid[row, col]) if 0 <= row < rows and 0 <= col < cols else None
            out.append(value if value is not None and -100 < value < 5000 else None)
        return out
    return heights


def profile_line(regions, lon, lat):
    """A straight line (California Albers) from the home to the nearest point on the 2016 shoreline,
    carried 20 m past it so the bottom of the cliff is included."""
    home = gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(CA_CRS).iloc[0]
    new = min(regions, key=lambda r: home.distance(r[2]))[2]
    shore = nearest_points(new, home)[0]
    length = home.distance(shore)
    if length == 0:
        return None
    dx, dy = (shore.x - home.x) / length, (shore.y - home.y) / length
    return LineString([(home.x, home.y), (shore.x + dx * 20, shore.y + dy * 20)])


def find_edge(distances_m, heights):
    """The sea-cliff top along a profile: (distance from the home in m, cliff height in m), or None.

    Walks out from the home to the first point where the ground falls steeply (STEEP) and follows the
    slope down to its foot, where it levels off. It counts as a sea cliff only if the drop is at least
    MIN_DROP_M and the foot is at the beach (low, and near the shoreline). That
    rules out hillsides above a road, garden terraces, and the low rock wall in front of a beach home."""
    points = [(d, h) for d, h in zip(distances_m, heights) if h is not None]
    if len(points) < 4:
        return None
    lowest = min(h for _, h in points)
    shoreline = distances_m[-1] - 20                       # the profile runs 20 m past the shoreline
    k = 0
    while k < len(points) - 3:
        d, h = points[k]
        ahead_d, ahead_h = points[k + 3]                   # about 6 m further out
        if (h - ahead_h) / (ahead_d - d) < STEEP:
            k += 1
            continue
        foot = k + 3                                       # follow the face down until it levels off
        while foot + 3 < len(points) and \
                (points[foot][1] - points[foot + 3][1]) / (points[foot + 3][0] - points[foot][0]) >= FLAT:
            foot += 1
        foot_h = points[foot][1]
        at_beach = foot_h - lowest <= BEACH_M and shoreline - points[foot][0] <= NEAR_WATER_M
        if h - foot_h >= MIN_DROP_M and at_beach:
            return d, h - lowest
        k = foot                                           # not a sea cliff: keep walking toward the water
    return None


def cliff_from_elevation(regions, lon, lat, fetch=elevations):
    """For a home: (distance to the cliff top in ft, cliff height in ft), or None if no cliff is found
    between it and the water (a beach home, or no elevation data)."""
    line = profile_line(regions, lon, lat)
    if line is None:
        return None
    distances = [i * STEP_M for i in range(int(line.length // STEP_M) + 1)]
    points = gpd.GeoSeries([line.interpolate(d) for d in distances], crs=CA_CRS).to_crs(4326)
    heights = fetch([(p.x, p.y) for p in points])
    found = find_edge(distances, heights)
    if found is None:
        return None
    return round(found[0] * FT_PER_M, 1), round(found[1] * FT_PER_M, 1)
