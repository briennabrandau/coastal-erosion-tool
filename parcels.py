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
MIN_HOME_VALUE = 10_000   # parcels assessed below this aren't homes (common areas, strips)


def _get(service, params, tries=2, timeout=45):
    """One request to a county or state map service, retried when it's slow or busy."""
    for attempt in range(tries):
        try:
            r = requests.get(service, timeout=timeout, params=params)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == tries - 1:
                raise


def _query(where, service=SERVICE, fields=FIELDS, tries=2, timeout=45):
    """Every parcel matching a filter, as a list of ArcGIS features (all pages)."""
    features, offset = [], 0
    while True:
        r = _get(service, tries=tries, timeout=timeout, params={
            'where': where, 'outFields': ','.join(fields), 'returnGeometry': 'true',
            'outSR': 4326, 'geometryPrecision': 6, 'f': 'json',   # 6 decimals is about 10 cm: plenty
            'resultOffset': offset, 'resultRecordCount': PAGE})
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
    if (a.get('Roll_LandValue') or 0) + building < MIN_HOME_VALUE:
        return None   # a strip, common area or easement with a token value, not a home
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
    return [h for h in homes if h and h['Lon'] is not None and on_this_street(h['Name'], street)]


def lookup(address, city):
    """One address -> its home record, or None if the county has no match."""
    number, *street = str(address).split()
    if not street:
        return None
    where = (f"UPPER(SitusAddress) LIKE '{_quote(number)} {_quote(street[0])}%' "
             f"AND UPPER(SitusCity) LIKE '{_quote(city.split(',')[0].strip())}%'")
    homes = [h for h in (to_home(f) for f in _query(where)) if h]
    return homes[0] if homes else None


# ---------- Every other California county (addresses and locations, no values) ----------
# The Department of Water Resources publishes one parcel layer covering all 58 counties.
# It has each parcel's address and location but no assessed values, so values are typed in.
STATE_SERVICE = ('https://gis.water.ca.gov/arcgis/rest/services/planning/'
                 'i15_Parcels_Assessor_Lightbox/MapServer/0/query')
STATE_FIELDS = ['SITE_ADDR', 'SITE_CITY', 'SITE_ZIP', 'COUNTYNAME', 'LATITUDE', 'LONGITUDE']


def street_base(street):
    """'Cliff Drive' -> 'CLIFF' (the name without Drive/Dr, Road/Rd, ...)."""
    words = str(street).upper().replace('.', '').split()
    if len(words) > 1 and (words[-1] in SUFFIXES or words[-1] in SUFFIXES.values()):
        words = words[:-1]
    return ' '.join(words)


_TO_CA = None


def lot_sqft(rings):
    """Area of a parcel outline (lon/lat rings) in square feet."""
    global _TO_CA
    from shapely.ops import transform
    if _TO_CA is None:   # built once: making a new converter for every parcel was the slow part
        from pyproj import Transformer
        _TO_CA = Transformer.from_crs(4326, 3310, always_xy=True).transform   # California Albers, meters
    return transform(_TO_CA, Polygon(rings[0])).area * 10.7639


def _state_home(feature):
    """One statewide parcel -> the columns the tool uses (value left blank)."""
    a = feature['attributes']
    rings = (feature.get('geometry') or {}).get('rings')
    lon, lat = a.get('LONGITUDE'), a.get('LATITUDE')
    if not lon or not lat:
        if not rings:
            return None
        center = Polygon(rings[0]).centroid
        lon, lat = center.x, center.y
    return {'Name': str(a.get('SITE_ADDR') or '').title(), 'Value ($)': float('nan'),
            'Square feet': None, 'Housing units': 1, 'Lon': lon, 'Lat': lat,
            'ZIP': str(a.get('SITE_ZIP') or '')[:5] or None,
            'Lot sqft': round(lot_sqft(rings)) if rings else None,
            'Source': 'California parcel map (DWR); value typed in'}


def on_this_street(address, street):
    """True if '4930 Cliff Dr' is on Cliff Dr, False for '4800 Opal Cliff Dr' (a different street that
    also contains the word). Compares the street name right after the house number."""
    words = county_style(address).split()
    while words and any(ch.isdigit() for ch in words[0]):   # house numbers like 4930, 602-4, 12B
        words = words[1:]
    name = street_base(street).split()
    if words[:len(name)] != name:
        return False
    wanted = county_style(street).split()[len(name):]          # the suffix asked for (DR, AVE...), if any
    found = [w for w in words[len(name):len(name) + 1] if w in SUFFIXES.values() or w in SUFFIXES]
    return not wanted or not found or county_style(found[0]) == county_style(wanted[0])


def homes_statewide(street, city, county=''):
    """Every parcel on a street in any California county, e.g. ('Cliff Dr', 'Capitola', 'Santa Cruz').
    Searches by city first; if nothing matches (e.g. outside city limits), by county instead."""
    base = _quote(street_base(street))
    on_street = (f"(UPPER(SITE_ADDR) LIKE '% {base} %' OR UPPER(SITE_ADDR) LIKE '% {base}')")
    places = []
    if city:
        town = _quote(city.split(',')[0].strip())
        # Fast try first: an exact, capitalized city name without UPPER() lets the map server use
        # its index instead of reading every parcel in California. If that finds nothing or fails
        # (a name written differently), the slower, more forgiving search below still runs.
        places.append(f"SITE_CITY = '{town}' AND (SITE_ADDR LIKE '% {base} %' OR SITE_ADDR LIKE '% {base}')")
        places.append(f"UPPER(SITE_CITY) LIKE '{town}%' AND {on_street}")
    if county:
        name = _quote(county.upper().replace(' COUNTY', '').strip())
        places.append(f"UPPER(COUNTYNAME) LIKE '{name}%' AND {on_street}")
    for n, where in enumerate(places):
        try:
            fast = n == 0 and city   # the fast try gets one short attempt; it's optional
            features = _query(where, STATE_SERVICE, STATE_FIELDS, *((1, 20) if fast else ()))
        except Exception:
            if fast:
                continue
            raise
        homes = [_state_home(f) for f in features]
        homes = [h for h in homes if h and h['Name'] and on_this_street(h['Name'], street)]
        if homes:
            return homes
    return []
