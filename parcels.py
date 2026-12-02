"""Home values and sizes from Los Angeles County's public assessor parcel map.

The county publishes every parcel with its address, assessed land and building value,
building size, housing units and shape. The tool uses it to fill in a new area automatically.
Only covers Los Angeles County (which includes Malibu).

Note: assessed values follow Proposition 13. They start at the purchase price and rise at most
2% a year, so homes owned for a long time are assessed well below what they'd sell for today.
"""
import requests
from shapely.geometry import Polygon

SERVICE = ('https://public.gis.lacounty.gov/public/rest/services/LACounty_Cache/'
           'LACounty_Parcel/MapServer/0/query')
FIELDS = ['SitusAddress', 'SitusCity', 'Roll_LandValue', 'Roll_ImpValue', 'Roll_Year', 'UseDescription'] + \
         [f'Units{i}' for i in range(1, 6)] + [f'SQFTmain{i}' for i in range(1, 6)]
PAGE = 1000   # the service returns at most 1,000 parcels per request


def _query(where):
    """Every parcel matching a filter, as a list of ArcGIS features (all pages)."""
    features, offset = [], 0
    while True:
        r = requests.get(SERVICE, timeout=30, params={
            'where': where, 'outFields': ','.join(FIELDS), 'returnGeometry': 'true',
            'outSR': 4326, 'f': 'json', 'resultOffset': offset, 'resultRecordCount': PAGE})
        r.raise_for_status()
        data = r.json()
        if 'error' in data:
            raise RuntimeError(data['error'].get('message', 'County map service error'))
        batch = data.get('features', [])
        features += batch
        if len(batch) < PAGE:
            return features
        offset += PAGE


SUFFIXES = {'ROAD': 'RD', 'STREET': 'ST', 'AVENUE': 'AVE', 'BOULEVARD': 'BLVD', 'DRIVE': 'DR',
            'HIGHWAY': 'HWY', 'LANE': 'LN', 'PLACE': 'PL', 'COURT': 'CT', 'TERRACE': 'TER', 'WAY': 'WAY'}


def county_style(street):
    """'Broad Beach Road' -> 'BROAD BEACH RD', the way the county writes street names."""
    return ' '.join(SUFFIXES.get(w, w) for w in str(street).upper().replace('.', '').split())


def _quote(text):
    return str(text).upper().replace("'", "''")


def to_home(feature):
    """One parcel -> the columns the tool uses, or None if it has no building on it."""
    a = feature['attributes']
    building = a.get('Roll_ImpValue') or 0
    if building <= 0:
        return None   # empty lot
    rings = (feature.get('geometry') or {}).get('rings')
    center = Polygon(rings[0]).centroid if rings else None
    units = sum(a.get(f'Units{i}') or 0 for i in range(1, 6)) or 1
    sqft = sum(a.get(f'SQFTmain{i}') or 0 for i in range(1, 6)) or None
    return {
        'Name': str(a.get('SitusAddress') or '').title(),
        'Value ($)': (a.get('Roll_LandValue') or 0) + building,
        'Square feet': sqft,
        'Housing units': units,
        'Lon': center.x if center else None,
        'Lat': center.y if center else None,
        'Source': f"LA County assessed value, {a.get('Roll_Year', '')} roll; location: parcel center",
    }


def homes_on_street(street, city):
    """Every home with a building on a street, e.g. ('Broad Beach Rd', 'Malibu')."""
    where = (f"UPPER(SitusAddress) LIKE '% {_quote(county_style(street))}%' "
             f"AND UPPER(SitusCity) LIKE '{_quote(city.split(',')[0].strip())}%'")
    homes = [to_home(f) for f in _query(where)]
    return [h for h in homes if h and h['Lon'] is not None]


def lookup(address, city):
    """One address -> its home record, or None if the county has no match."""
    number, *street = str(address).split()
    if not street:
        return None
    where = (f"UPPER(SitusAddress) LIKE '{_quote(number)} {_quote(street[0])}%' "
             f"AND UPPER(SitusCity) LIKE '{_quote(city.split(',')[0].strip())}%'")
    homes = [h for h in (to_home(f) for f in _query(where)) if h]
    return homes[0] if homes else None
