"""Address lookup and shoreline measuring for the California coast (USGS 1998/2002 and 2016)."""
import os
import time

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import Point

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


def measure(regions, lon, lat):
    """Distance (ft) to the 2016 shoreline and erosion rate (ft/yr) at one point."""
    point = gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(CA_CRS).iloc[0]
    region, old, new, old_year = min(regions, key=lambda r: point.distance(r[2]))
    dist_new = point.distance(new) * FT_PER_M
    dist_old = point.distance(old) * FT_PER_M
    rate = (dist_old - dist_new) / (NEW_YEAR - old_year)
    return round(dist_new), round(rate, 2)


def auto_measure(props, city, regions, progress=None):
    """Fill blank distances by looking up each address. Returns (props, rates, not_found)."""
    props = props.copy()
    rates, not_found = [], []
    for n, (i, row) in enumerate(props.iterrows()):
        if progress:
            progress(n / len(props), f"Measuring {row['Name']}")
        coords = geocode(f"{row['Name']}, {city}")
        if coords is None:
            not_found.append(row['Name'])
            continue
        dist, rate = measure(regions, *coords)
        rates.append(rate)
        if pd.isna(row['Distance (ft)']):
            props.loc[i, 'Distance (ft)'] = dist
        if pd.isna(row.get('Erosion rate (ft/yr)')):
            props.loc[i, 'Erosion rate (ft/yr)'] = rate
    return props, rates, not_found
