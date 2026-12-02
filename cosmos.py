"""Projected 2100 shorelines from USGS CoSMoS-COAST (Vitousek et al., 2023, doi:10.5066/P9CJMB2H).

For each home, the shoreline's movement by 2100 is measured along the line from the
starting shoreline to the home, for a chosen amount of sea-level rise. Case 3: erosion is
not stopped by walls and beaches aren't assumed to grow, which fits "what if we don't act".
"""
import os

import geopandas as gpd
from shapely.geometry import LineString, Point

import geo

START_YEAR, END_YEAR = 2020, 2100   # CoSMoS-COAST projection period
SCENARIOS_CM = [50, 100, 200]       # sea-level rise by 2100 offered in the tool


def load(folder):
    """Starting shoreline and 2100 shorelines, keyed by stretch ID, in the California projection."""
    start = gpd.read_file(os.path.join(folder, 'CA_initial_shoreline.shp')).to_crs(geo.CA_CRS)
    final = gpd.read_file(os.path.join(folder, 'CA_C3_final_shorelines.shp')).to_crs(geo.CA_CRS)
    return {'start': start.set_index('ID').geometry,
            'final': {cm: g.set_index('ID').geometry for cm, g in final.groupby('SLR_cm')}}


def retreat_ft(data, lon, lat, slr_cm, max_gap_m=2000):
    """How far inland (ft) the shoreline moves by 2100 at a home; negative means it builds out.
    None if the home isn't near a modeled stretch of coast."""
    home = gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(geo.CA_CRS).iloc[0]
    distances = data['start'].distance(home)
    stretch = distances.idxmin()
    if distances[stretch] > max_gap_m or slr_cm not in data['final']:
        return None
    start_line = data['start'][stretch]
    p0 = start_line.interpolate(start_line.project(home))
    dx, dy = home.x - p0.x, home.y - p0.y
    length = (dx ** 2 + dy ** 2) ** 0.5
    if length < 1:
        return None
    nx, ny = dx / length, dy / length                      # pointing inland, toward the home
    ray = LineString([(p0.x - nx * max_gap_m, p0.y - ny * max_gap_m),
                      (p0.x + nx * max_gap_m, p0.y + ny * max_gap_m)])
    crossing = ray.intersection(data['final'][slr_cm][stretch])
    points = [crossing] if crossing.geom_type == 'Point' else list(getattr(crossing, 'geoms', []))
    points = [p for p in points if p.geom_type == 'Point']
    if not points:
        return None
    nearest = min(points, key=lambda p: p.distance(p0))
    return ((nearest.x - p0.x) * nx + (nearest.y - p0.y) * ny) * geo.FT_PER_M


def rate_ft_per_year(data, lon, lat, slr_cm):
    moved = retreat_ft(data, lon, lat, slr_cm)
    return None if moved is None else moved / (END_YEAR - START_YEAR)
