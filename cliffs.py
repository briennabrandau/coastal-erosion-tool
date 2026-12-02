"""Coastal cliff edges and cliff retreat rates for all of California (USGS Open-File Report 2007-1112).

USGS traced the top edge of the coastal cliffs from airborne lidar (1998-2002) and measured how fast
each stretch has retreated since the 1930s, along shore-normal lines every 20 m. For homes on a bluff
this is what matters, not the waterline: the tool measures each home's distance to the cliff edge,
moves the edge forward to today at its measured retreat rate, and uses that rate for the home.

Files: cliffs/<region>_edge.shp and cliffs/<region>_rates.shp (made by tools/prepare_cliffs.py).
"""
import glob
import os

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point
from shapely.ops import nearest_points

CA_CRS = 'EPSG:3310'   # California Albers, meters
FT_PER_M = 3.28084
TODAY = 2026
MAX_EDGE_M = 100        # a cliff edge farther than this from a home isn't treated as its cliff
MAX_RATE_M = 150        # use the retreat rate measured within this distance


def load(folder):
    """All regions' cliff edges and retreat-rate lines, in meters. None if the folder is empty."""
    edges = [gpd.read_file(f) for f in sorted(glob.glob(os.path.join(folder, '*_edge.shp')))]
    rates = [gpd.read_file(f) for f in sorted(glob.glob(os.path.join(folder, '*_rates.shp')))]
    if not edges or not rates:
        return None
    edge = gpd.GeoDataFrame(pd.concat([e.to_crs(CA_CRS) for e in edges], ignore_index=True), crs=CA_CRS)
    rate = gpd.GeoDataFrame(pd.concat([r.to_crs(CA_CRS) for r in rates], ignore_index=True), crs=CA_CRS)
    return {'edge': edge, 'rate': rate}


def to_ca(lon, lat):
    return gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(CA_CRS).iloc[0]


def nearest(frame, point, max_m):
    """(row, distance in m) of the nearest feature within max_m, or (None, None)."""
    hits = frame.sindex.query(point.buffer(max_m), predicate='intersects')
    if len(hits) == 0:
        return None, None
    near = frame.iloc[hits]
    distances = near.distance(point)
    i = distances.idxmin()
    return frame.loc[i], float(distances[i])


def cliff_at(data, lon, lat, shoreline_distance=None):
    """For a home at lon/lat: (distance to the cliff edge today in ft, cliff retreat rate in ft/yr),
    or None if there's no cliff between it and the water.

    shoreline_distance(lon, lat) -> ft, if given, checks the cliff is on the water side of the home
    (a cliff behind a beachfront home isn't what threatens it)."""
    if data is None:
        return None
    home = to_ca(lon, lat)
    edge, edge_m = nearest(data['edge'], home, MAX_EDGE_M)
    if edge is None:
        return None
    on_edge = nearest_points(edge.geometry, home)[0]
    if shoreline_distance is not None:
        if edge_m * FT_PER_M >= shoreline_distance(lon, lat):
            return None   # farther than the water itself: a gap in the cliff map, not this home's cliff
        cliff_lonlat = gpd.GeoSeries([on_edge], crs=CA_CRS).to_crs(4326).iloc[0]
        if shoreline_distance(cliff_lonlat.x, cliff_lonlat.y) >= shoreline_distance(lon, lat):
            return None   # the cliff is behind the home, not between it and the water
    line, _ = nearest(data['rate'], on_edge, MAX_RATE_M)
    rate_ft = max(-float(line['EPR']), 0.0) * FT_PER_M if line is not None else 0.0
    today_ft = edge_m * FT_PER_M - rate_ft * (TODAY - int(edge['year']))
    return max(round(today_ft, 1), 0.0), round(rate_ft, 2)


def retreat_rate(data, lon, lat, max_m=300):
    """The cliff retreat rate (ft/yr) USGS measured nearest a home, within max_m, or None."""
    if data is None:
        return None
    line, _ = nearest(data['rate'], to_ca(lon, lat), max_m)
    return round(max(-float(line['EPR']), 0.0) * FT_PER_M, 2) if line is not None else None
