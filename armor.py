"""Existing seawalls, revetments and other shore armoring, from the California Coastal Commission's
statewide armoring inventory (published by the California Natural Resources Agency).

Where armoring stands between homes and the water, erosion is held back until it fails, so the
measured rate overstates how soon homes are lost. The tool uses this to start erosion when the
armoring is expected to fail instead of today.
"""
import geopandas as gpd
import requests
from shapely.geometry import LineString, Point, shape
from shapely.ops import nearest_points

CA_CRS = 'EPSG:3310'
SERVICE = ('https://gis.cnra.ca.gov/arcgis/rest/services/Ocean/CSMW_Coastal_Erosion_Armoring/'
           'MapServer/0/query')
FIELDS = ['ArmorCat', 'TypShrPar', 'SbTypShrPa', 'MatPri', 'Condition']
NEAR_M = 30   # armoring this close to the line from a home to the water counts as protecting it


def fetch(west, south, east, north):
    """All mapped armoring in a box (lon/lat), as lines in California Albers meters with their type."""
    r = requests.get(SERVICE, timeout=30, params={
        'geometry': f'{west},{south},{east},{north}', 'geometryType': 'esriGeometryEnvelope', 'inSR': 4326,
        'spatialRel': 'esriSpatialRelIntersects', 'outFields': ','.join(FIELDS), 'returnGeometry': 'true',
        'outSR': 4326, 'f': 'geojson'})
    r.raise_for_status()
    features = r.json().get('features', [])
    if not features:
        return gpd.GeoDataFrame({f: [] for f in FIELDS}, geometry=[], crs=CA_CRS)
    frame = gpd.GeoDataFrame([f.get('properties') or {} for f in features],
                             geometry=[shape(f['geometry']) for f in features], crs=4326)
    return frame.to_crs(CA_CRS)


def describe(row):
    """'Revetment (rock), fair condition' from an armoring record."""
    clean = lambda v: v if isinstance(v, str) and v.strip() and v.strip().lower() not in ('nan', 'none') else None
    kind = clean(row.get('SbTypShrPa')) or clean(row.get('TypShrPar')) or clean(row.get('ArmorCat')) or 'Armoring'
    material = clean(row.get('MatPri'))
    condition = clean(row.get('Condition'))
    if condition and condition.lower() == 'unknown':
        condition = None
    text = str(kind)
    if material and material.lower() not in text.lower():
        text += f' ({material.lower().replace(", unknown", "")})'
    if condition:
        text += f', {condition.lower()} condition'
    return text


def protecting(armoring, regions, lon, lat):
    """The armoring between a home and the water, as a description, or None."""
    if armoring is None or armoring.empty:
        return None
    home = gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(CA_CRS).iloc[0]
    new = min(regions, key=lambda r: home.distance(r[2]))[2]
    shore = nearest_points(new, home)[0]
    path = LineString([home, shore])
    close = armoring[armoring.distance(path) <= NEAR_M]
    if close.empty:
        return None
    return describe(close.iloc[0])
