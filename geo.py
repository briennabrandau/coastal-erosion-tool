"""Address lookup and shoreline measuring for the California coast (USGS 1998/2002 and 2016)."""
import os
import time

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import Point, box
from shapely.ops import nearest_points

OLD_YEARS = {'NorCal': 2002, 'CenCal': 1998, 'SoCal': 1998}   # older USGS survey year per region
NEW_YEAR = 2016
CA_CRS = 'EPSG:3310'   # California Albers: one map projection for the whole state
FT_PER_M = 3.281


def shoreline_path(folder, region, year):
    return os.path.join(folder, f"{region}_{year}_shoreline", f"{region}_{year}_shoreline.shp")


def load_shorelines(folder):
    """Return a list of (region, old_line, new_line, old_year) for every region with both years."""
    regions = []
    for region, old_year in OLD_YEARS.items():
        old_path = shoreline_path(folder, region, old_year)
        new_path = shoreline_path(folder, region, NEW_YEAR)
        if os.path.exists(old_path) and os.path.exists(new_path):
            old = gpd.read_file(old_path).to_crs(CA_CRS).union_all()
            new = gpd.read_file(new_path).to_crs(CA_CRS).union_all()
            regions.append((region, old, new, old_year))
    return regions


def geocode(address):
    """Address -> (longitude, latitude), or None. ArcGIS first, OpenStreetMap as backup."""
    try:
        r = requests.get(
            'https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates',
            params={'SingleLine': address, 'f': 'json', 'maxLocations': 1}, timeout=20)
        candidates = r.json().get('candidates', [])
        if candidates and candidates[0]['score'] >= 90:
            loc = candidates[0]['location']
            return loc['x'], loc['y']
    except Exception:
        pass
    try:
        time.sleep(1)
        r = requests.get('https://nominatim.openstreetmap.org/search',
                         params={'q': address, 'format': 'json', 'limit': 1}, timeout=20,
                         headers={'User-Agent': 'coastal-erosion-decision-tool'})
        results = r.json()
        if results:
            return float(results[0]['lon']), float(results[0]['lat'])
    except Exception:
        pass
    return None


def zip_of(address):
    """The ZIP code of an address or street ('Cliff Dr, Capitola, CA'), or None."""
    try:
        r = requests.get(
            'https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates',
            params={'SingleLine': address, 'f': 'json', 'maxLocations': 1, 'outFields': 'Postal'}, timeout=20)
        candidates = r.json().get('candidates', [])
        postal = candidates[0]['attributes'].get('Postal') if candidates else None
        return str(postal)[:5] if postal else None
    except Exception:
        return None


_TO_CA = None


def to_ca(lon, lat):
    """(lon, lat) -> a point in California Albers meters. One shared converter: building a new one
    for every home (as GeoSeries.to_crs does) was slower than the measuring itself."""
    global _TO_CA
    if _TO_CA is None:
        from pyproj import Transformer
        _TO_CA = Transformer.from_crs(4326, CA_CRS, always_xy=True)
    return Point(*_TO_CA.transform(lon, lat))


def _distances(point, region):
    """Distance (m) from a point to a region's 2016 and old shorelines."""
    return point.distance(region[2]), point.distance(region[1])


def _result(region, dist_new, dist_old):
    rate = (dist_old - dist_new) * FT_PER_M / (NEW_YEAR - region[3])
    return round(dist_new * FT_PER_M), round(rate, 2)


def measure(regions, lon, lat):
    """Distance (ft) to the 2016 shoreline and erosion rate (ft/yr) at one point."""
    point = to_ca(lon, lat)
    region = min(regions, key=lambda r: point.distance(r[2]))
    return _result(region, *_distances(point, region))


NEARBY_M = 5000   # measure against the shoreline within 5 km of the homes, not the whole state


def nearby_regions(regions, lonlats):
    """The shorelines cut down to the stretch within NEARBY_M of these points, in the same form as
    regions. For homes within a few thousand feet of the water (every home the finder keeps), every
    distance and nearest point comes out the same as with the full statewide lines, only much faster."""
    points = [to_ca(lon, lat) for lon, lat in lonlats]
    if not points:
        return regions
    xs, ys = [p.x for p in points], [p.y for p in points]
    area = box(min(xs) - NEARBY_M, min(ys) - NEARBY_M, max(xs) + NEARBY_M, max(ys) + NEARBY_M)
    near = [(r[0], r[1].intersection(area), r[2].intersection(area), r[3]) for r in regions]
    near = [r for r in near if not r[1].is_empty and not r[2].is_empty]
    return near or regions


def measure_many(regions, lonlats):
    """measure() for many points at once, much faster: the statewide shorelines are cut down to the
    stretch near these homes first. A point whose nearest shoreline isn't inside that stretch is
    measured against the full lines, so the answers are exactly the same as measure()."""
    points = [to_ca(lon, lat) for lon, lat in lonlats]
    if not points:
        return []
    xs, ys = [p.x for p in points], [p.y for p in points]
    area = box(min(xs) - NEARBY_M, min(ys) - NEARBY_M, max(xs) + NEARBY_M, max(ys) + NEARBY_M)
    nearby = [(r[0], r[1].intersection(area), r[2].intersection(area), r[3]) for r in regions]
    results = []
    for point, lonlat in zip(points, lonlats):
        best = None
        for full, near in zip(regions, nearby):
            if near[2].is_empty or near[1].is_empty:
                continue
            dist_new, dist_old = _distances(point, near)
            if best is None or dist_new < best[1]:
                best = (full, dist_new, dist_old)
        # inside the stretch, a distance under NEARBY_M is exact; anything else goes the slow way
        if best is None or best[1] > NEARBY_M or best[2] > NEARBY_M:
            results.append(measure(regions, *lonlat))
        else:
            results.append(_result(*best))
    return results


def auto_measure(props, city, regions, progress=None):
    """Fill blank distances by looking up each address. Returns (props, rates, not_found)."""
    props = props.copy()
    rates, not_found = [], []
    for n, (i, row) in enumerate(props.iterrows()):
        if pd.notna(row.get('Distance (ft)')) and pd.notna(row.get('Erosion rate (ft/yr)')):
            continue   # already measured
        if progress:
            progress(n / len(props), f"Measuring {row['Name']}")
        coords = geocode(f"{row['Name']}, {city}")
        if coords is None:
            not_found.append(row['Name'])
            continue
        dist, rate = measure(regions, *coords)
        rates.append(rate)
        props.loc[i, 'Lon'], props.loc[i, 'Lat'] = coords   # kept for the map
        if pd.isna(row['Distance (ft)']):
            props.loc[i, 'Distance (ft)'] = dist
        if pd.isna(row.get('Erosion rate (ft/yr)')):
            props.loc[i, 'Erosion rate (ft/yr)'] = rate
    return props, rates, not_found


# ---------- For the map ----------
def address_of(name):
    """'OceanAire (100 Esplanade) - front third' -> '100 Esplanade'; plain addresses pass through."""
    import re
    inside = re.search(r'\((\d+[^)]*)\)', str(name))
    return inside.group(1) if inside else str(name)


def geocode_many(names, city, workers=8):
    """Look up many addresses at once. Returns {name: (lon, lat) or None}."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(workers) as pool:
        found = pool.map(lambda n: geocode(f"{address_of(n)}, {city}"), names)
    return dict(zip(names, found))


def lines_near(regions, lon_min, lat_min, lon_max, lat_max, margin_m=400):
    """The 1998/2002 and 2016 shorelines inside a box, in the California map projection.
    Returns (old_line, new_line, old_year) clipped to the box, or None if no region covers it."""
    from shapely.geometry import box
    corners = gpd.GeoSeries([Point(lon_min, lat_min), Point(lon_max, lat_max)], crs=4326).to_crs(CA_CRS)
    (x1, y1), (x2, y2) = [(p.x, p.y) for p in corners]
    area = box(min(x1, x2) - margin_m, min(y1, y2) - margin_m, max(x1, x2) + margin_m, max(y1, y2) + margin_m)
    for region, old, new, old_year in regions:
        clipped = new.intersection(area)
        if not clipped.is_empty:
            return old.intersection(area), clipped, old_year
    return None


def shift_inland(line, distance_m, inland_point):
    """Move a shoreline `distance_m` toward `inland_point` (a projected point on land)."""
    from shapely.geometry import LineString, MultiLineString
    parts = list(line.geoms) if isinstance(line, MultiLineString) else [line]
    moved = []
    for part in parts:
        if not isinstance(part, LineString) or part.length == 0:
            continue
        left, right = part.offset_curve(distance_m), part.offset_curve(-distance_m)
        chosen = left if left.distance(inland_point) < right.distance(inland_point) else right
        # a wiggly line can come back in pieces: keep each piece
        moved += [g for g in getattr(chosen, 'geoms', [chosen]) if isinstance(g, LineString) and not g.is_empty]
    return MultiLineString(moved) if moved else line


def to_paths(line):
    """Projected (Multi)LineString -> list of [[lon, lat], ...] paths for drawing."""
    from shapely.geometry import LineString
    if line is None or line.is_empty:
        return []
    parts = list(line.geoms) if hasattr(line, 'geoms') else [line]
    parts = [p for p in parts if isinstance(p, LineString) and not p.is_empty]
    if not parts:
        return []
    lonlat = gpd.GeoSeries(parts, crs=CA_CRS).to_crs(4326)
    return [[list(c) for c in part.coords] for part in lonlat]


def wall_offset_ft(regions, lon, lat, outlines):
    """How far a home's building reaches toward the water past its map point, in ft (0 if unknown).

    Homes are placed at a parcel or address point, often mid-lot, but the cliff edge threatens the
    building's ocean-facing wall first. outlines: building outlines (buildings.footprints)."""
    if outlines is None or outlines.empty:
        return 0.0
    point = to_ca(lon, lat)
    hits = outlines.sindex.query(point.buffer(15), predicate='intersects')
    if len(hits) == 0:
        return 0.0
    near = outlines.geometry.iloc[hits]
    shape = near.iloc[int(near.distance(point).argmin())]
    region = min(regions, key=lambda r: point.distance(r[2]))
    water = nearest_points(region[2], point)[0]
    length = point.distance(water)
    if length < 1:
        return 0.0
    ux, uy = (water.x - point.x) / length, (water.y - point.y) / length   # toward the water
    reach = max((x - point.x) * ux + (y - point.y) * uy for x, y in shape.exterior.coords)
    return max(reach, 0.0) * FT_PER_M


def fill_cliffs(props, regions, cliff_data, progress=None, outlines=None):
    """Fill blank cliff-edge distances for homes on a bluff, and use the cliff's retreat rate.

    First choice: the bluff top found from lidar ground elevation (bluff.py), which is current and has
    no gaps. Backup: USGS's 1998-2002 cliff-edge map moved forward to today. The retreat rate is the
    one USGS measured for the nearest stretch of cliff. Beach homes (no cliff in front) are left as is.
    With building outlines, the distance is from the building's ocean-facing wall, not the home's map point.
    Returns (props, number of homes filled)."""
    from concurrent.futures import ThreadPoolExecutor
    import bluff
    import cliffs
    props = props.copy()
    if 'Distance to cliff edge (ft)' not in props:
        props['Distance to cliff edge (ft)'] = float('nan')
    todo = [i for i, row in props.iterrows()
            if pd.isna(row['Distance to cliff edge (ft)']) and pd.notna(row.get('Lon')) and pd.notna(row.get('Lat'))]
    shore = lambda lon, lat: measure(regions, lon, lat)[0]

    # One elevation picture for the whole stretch (fast); point-by-point requests only if that fails
    fetch = bluff.elevations
    if todo:
        pad = 0.003   # about 300 m, so the line from each home to the water is inside
        lons, lats = props.loc[todo, 'Lon'], props.loc[todo, 'Lat']
        try:
            fetch = bluff.area_grid(lons.min() - pad, lats.min() - pad, lons.max() + pad, lats.max() + pad)
        except Exception:
            pass

    def one(i):
        lon, lat = props.at[i, 'Lon'], props.at[i, 'Lat']
        try:
            found = bluff.cliff_from_elevation(regions, lon, lat, fetch=fetch)
        except Exception:
            found = None
        if found:
            return found[0], cliffs.retreat_rate(cliff_data, lon, lat), found[1]
        mapped = cliffs.cliff_at(cliff_data, lon, lat, shore)
        return (*mapped, None) if mapped else None   # the USGS map gives no height

    results = []
    with ThreadPoolExecutor(8) as pool:
        for n, found in enumerate(pool.map(one, todo)):
            if progress:
                progress(n / max(len(todo), 1), f'checking home {n + 1} of {len(todo)} for a bluff (lidar elevation)')
            results.append(found)
    if hasattr(outlines, 'result'):   # still downloading alongside the elevation work: wait for it now
        outlines = outlines.result()
    filled = 0
    for i, found in zip(todo, results):
        if found:
            distance, rate, height = found
            offset = wall_offset_ft(regions, props.at[i, 'Lon'], props.at[i, 'Lat'], outlines)
            props.loc[i, 'Distance to cliff edge (ft)'] = max(round(distance - offset, 1), 0.0)
            props.loc[i, CLIFF_HEIGHT] = height
            if rate:
                props.loc[i, SHORE_RATE] = props.at[i, 'Erosion rate (ft/yr)'] if 'Erosion rate (ft/yr)' in props else None
                props.loc[i, 'Erosion rate (ft/yr)'] = rate
            filled += 1
    return props, filled


def find_armoring(props, regions):
    """Mark homes with mapped seawalls or revetments between them and the water (Coastal Commission
    inventory). Adds an 'Armoring' column. Returns (props, number of homes protected)."""
    import armor
    props = props.copy()
    props['Armoring'] = None
    placed = props.dropna(subset=['Lon', 'Lat'])
    if placed.empty:
        return props, 0
    pad = 0.003
    try:
        walls = armor.fetch(placed['Lon'].min() - pad, placed['Lat'].min() - pad,
                            placed['Lon'].max() + pad, placed['Lat'].max() + pad)
    except Exception:
        return props, 0
    for i, row in placed.iterrows():
        props.at[i, 'Armoring'] = armor.protecting(walls, regions, row['Lon'], row['Lat'])
    return not_a_cliff(props), int(props['Armoring'].notna().sum())


# Columns kept with each home but not shown in the table
CLIFF_HEIGHT = 'Cliff height (ft)'     # from lidar; blank when the edge came from the USGS cliff map
SHORE_RATE = 'Shoreline rate (ft/yr)'  # the shoreline erosion rate, before a cliff rate replaced it
WALL_NOT_CLIFF_FT = 20   # a "cliff" this low with a mapped wall in front is the wall's own face


def not_a_cliff(props):
    """Undo cliff edges that are really a seawall or revetment. At a beach behind a rock revetment
    (e.g. St. Malo, Oceanside) the lidar sees the wall's 4-6 m face as a small cliff. Real armored
    bluffs (Pacifica's Esplanade, ~65 ft) are far taller, so they keep their cliff edge."""
    if CLIFF_HEIGHT not in props or 'Armoring' not in props:
        return props
    wall_face = props['Armoring'].notna() & props[CLIFF_HEIGHT].notna() & (props[CLIFF_HEIGHT] < WALL_NOT_CLIFF_FT)
    for i in props.index[wall_face]:
        props.at[i, 'Distance to cliff edge (ft)'] = None
        props.at[i, CLIFF_HEIGHT] = None
        if SHORE_RATE in props and pd.notna(props.at[i, SHORE_RATE]):
            props.at[i, 'Erosion rate (ft/yr)'] = props.at[i, SHORE_RATE]
    return props
