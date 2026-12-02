"""Every building along a stretch of coast, from OpenStreetMap, to count who's affected.

The area spreadsheets list the homes with known values. This finds all the other buildings
in the same stretch (OpenStreetMap footprints, via the free Overpass service) and works out
which ones erosion reaches by 2100, so the household count covers the whole coast.
"""
import pandas as pd
import requests

import engine
import geo

# The free OpenStreetMap lookup service, plus public backup copies to try when one is busy
OVERPASS_SERVERS = ['https://overpass-api.de/api/interpreter',
                    'https://overpass.private.coffee/api/interpreter',
                    'https://overpass.kumi.systems/api/interpreter',
                    'https://maps.mail.ru/osm/tools/overpass/api/interpreter']
SKIP = {'garage', 'garages', 'shed', 'carport', 'roof', 'hut', 'kiosk', 'toilets', 'service'}


def overpass(query, servers=None, wait=20):
    """Run an OpenStreetMap query, trying each server in turn until one answers.
    servers: how many of the servers to try (all by default); wait: seconds to wait for each."""
    last_error = None
    for url in OVERPASS_SERVERS[:servers]:
        try:
            r = requests.post(url, data={'data': query}, timeout=(6, wait),   # give up on a busy server fast
                              headers={'User-Agent': 'coastal-erosion-decision-tool'})
            r.raise_for_status()
            return r.json()
        except Exception as error:   # busy (502/504/429) or unreachable: try the next one
            last_error = error
    raise RuntimeError(f'all OpenStreetMap servers are busy right now ({last_error})')


def fetch(south, west, north, east, servers=None, wait=20):
    """Building centers and tags inside a box (lat/lon)."""
    query = (f'[out:json][timeout:30];way["building"]({south},{west},{north},{east});out center tags;')
    rows = []
    for e in overpass(query, servers=servers, wait=wait).get('elements', []):
        tags, center = e.get('tags', {}), e.get('center')
        kind = tags.get('building', 'yes')
        if not center or kind in SKIP:
            continue
        flats = pd.to_numeric(tags.get('building:flats'), errors='coerce')
        rows.append({'lon': center['lon'], 'lat': center['lat'], 'kind': kind,
                     'units': int(flats) if pd.notna(flats) and flats > 0 else None,
                     'address': ' '.join(x for x in [tags.get('addr:housenumber'), tags.get('addr:street')] if x),
                     'zip': (tags.get('addr:postcode') or '')[:5] or None})
    return pd.DataFrame(rows, columns=['lon', 'lat', 'kind', 'units', 'address', 'zip'])


def cliff_gap_ft(props):
    """How much closer the cliff edge is than the waterline, from homes that have both (0 if none)."""
    both = props.dropna(subset=['Distance (ft)', engine.CLIFF_COLUMN])
    if both.empty:
        return 0.0
    return float((both['Distance (ft)'] - both[engine.CLIFF_COLUMN]).median())


def reached_by_2100(props, s, coords, regions, fetcher=fetch):
    """All buildings in the stretch covered by the listed homes, with the year erosion reaches each.

    Returns a table of buildings (lon, lat, kind, units, address, year, listed) or None if
    the homes can't be placed. 'listed' is True for buildings that are already in the spreadsheet."""
    pts = pd.DataFrame([{'name': n, 'lon': c[0], 'lat': c[1]} for n, c in coords.items() if c])
    if pts.empty:
        return None
    rate = engine.area_rate(s)
    gap = cliff_gap_ft(props)
    start = max(s['erosion_starts'], engine.BASE_YEAR) if gap else s['erosion_starts']
    reach_ft = rate * (engine.END_YEAR - start) + gap          # how far from the 2016 shoreline is reached
    reach_m = reach_ft / geo.FT_PER_M

    near = geo.lines_near(regions, pts['lon'].min(), pts['lat'].min(), pts['lon'].max(), pts['lat'].max(),
                          margin_m=100)
    if near is None:
        return None
    shoreline = near[1]
    zone = shoreline.buffer(reach_m + 30, cap_style='flat')   # the strip erosion crosses by 2100
    box = geo.gpd.GeoSeries([zone], crs=geo.CA_CRS).to_crs(4326).total_bounds
    found = fetcher(box[1], box[0], box[3], box[2])
    if found.empty:
        return found.assign(year=[], listed=[])

    where = geo.gpd.GeoSeries(geo.gpd.points_from_xy(found['lon'], found['lat']), crs=4326).to_crs(geo.CA_CRS)
    homes = geo.gpd.GeoSeries(geo.gpd.points_from_xy(pts['lon'], pts['lat']), crs=4326).to_crs(geo.CA_CRS)
    found['distance_ft'] = where.distance(shoreline).values * geo.FT_PER_M
    found['year'] = [round(start + max(d - gap, 0) / rate) for d in found['distance_ft']]
    found['listed'] = [homes.distance(p).min() < 25 for p in where]     # within 25 m of a listed home
    # keep buildings on the land side: between the 2016 shoreline and where it would be in 2100
    inland_line = geo.shift_inland(shoreline, reach_m, homes.union_all().centroid)
    landward = (where.distance(inland_line) <= reach_m + 1).values
    inside = where.within(zone).values & landward
    return found[inside & (found['year'] <= engine.END_YEAR)].reset_index(drop=True)


def household_count(found, listed_households):
    """Households reached by 2100 along the whole stretch: the listed homes' count plus every other
    building found (1 household each, or OpenStreetMap's flat count when given).
    Returns (households, other_buildings, apartment_buildings_without_counts)."""
    unlisted = found[~found['listed']]
    extra = unlisted['units'].fillna(1).sum()
    unknown_apartments = int(((unlisted['kind'] == 'apartments') & unlisted['units'].isna()).sum())
    return listed_households + extra, len(unlisted), unknown_apartments


# ---------- Finding homes on a street anywhere (no values) ----------
def street_pattern(street):
    """'Cliff Dr' -> a case-insensitive pattern matching 'Cliff Drive' or 'Cliff Dr' in OpenStreetMap."""
    import re
    from parcels import SUFFIXES
    words = str(street).replace('.', '').split()
    if not words:
        return None
    last = words[-1].upper()
    full = {v: k for k, v in SUFFIXES.items()}
    if last in SUFFIXES or last in full:
        long_form = last if last in SUFFIXES else full[last]
        short_form = SUFFIXES[long_form]
        base = ' '.join(re.escape(w) for w in words[:-1])
        return f'^{base} ({long_form.title()}|{short_form.title()})$'
    return f"^{' '.join(re.escape(w) for w in words)}( .*)?$"


def street_box(street, city):
    """Bounding box (south, west, north, east) of a named street near a city.

    Finds the street's rough location with the address lookup first, then asks OpenStreetMap only
    for streets with that name within 3 km, which is much faster than searching a whole city."""
    spot = geo.geocode(f"{street}, {city}")
    if spot is None:
        return None
    lon, lat = spot
    query = (f'[out:json][timeout:30];way["highway"]["name"~"{street_pattern(street)}",i]'
             f'(around:3000,{lat},{lon});out geom;')
    points = [(p['lat'], p['lon']) for e in overpass(query).get('elements', []) for p in e.get('geometry', [])]
    if not points:
        return None
    lats, lons = zip(*points)
    pad = 0.0015   # about 150 m, to include homes set back from the street
    return min(lats) - pad, min(lons) - pad, max(lats) + pad, max(lons) + pad


def homes_near_street(street, city):
    """Buildings around a street anywhere in California (OpenStreetMap). No values: those are typed in.
    Returns a list of homes (same columns as parcels.homes_on_street), or None if the street isn't found."""
    # One OpenStreetMap request instead of two: find the street with the address lookup
    # (fast, not OpenStreetMap), then ask only for buildings within about 450 m of it.
    spot = geo.geocode(f"{street}, {city}")
    if spot is None:
        return None
    lon, lat = spot
    box = (lat - 0.004, lon - 0.005, lat + 0.004, lon + 0.005)
    found = fetch(*box)
    homes = []
    for i, b in found.iterrows():
        homes.append({'Name': b['address'] or f"Building near {street.title()} #{i + 1}",
                      'Value ($)': float('nan'), 'Square feet': None,
                      'Housing units': b['units'] if pd.notna(b['units']) else 1,
                      'Lon': b['lon'], 'Lat': b['lat'], 'ZIP': b['zip'],
                      'Source': 'OpenStreetMap building; value typed in'})
    return homes



def footprints(south, west, north, east):
    """Building outlines in a box, with floor counts where OpenStreetMap has them.
    Returns a GeoDataFrame (geometry in California Albers meters, levels or None)."""
    from shapely.geometry import Polygon
    query = f'[out:json][timeout:30];way["building"]({south},{west},{north},{east});out geom tags;'
    shapes, levels = [], []
    for e in overpass(query, servers=2, wait=12).get('elements', []):   # sizes are a nice-to-have: don't wait long
        points = [(p['lon'], p['lat']) for p in e.get('geometry', [])]
        if len(points) < 4:
            continue
        shapes.append(Polygon(points))
        floors = pd.to_numeric(e.get('tags', {}).get('building:levels'), errors='coerce')
        levels.append(float(floors) if pd.notna(floors) and floors > 0 else None)
    frame = geo.gpd.GeoDataFrame({'levels': levels}, geometry=shapes, crs=4326)
    return frame.to_crs(geo.CA_CRS)


def floor_area_sqft(homes, outlines, default_levels=2):
    """Rough living area for each home: its building outline x floors (2 if unknown), in sq ft.
    Homes sharing one building (apartments, condos) split it. None where no outline is within 15 m."""
    if outlines is None or outlines.empty:
        return [None] * len(homes)
    points = geo.gpd.GeoSeries(geo.gpd.points_from_xy(homes['Lon'], homes['Lat']), crs=4326).to_crs(geo.CA_CRS)
    which = []
    for p in points:
        hits = outlines.sindex.query(p.buffer(15), predicate='intersects')
        if len(hits) == 0:
            which.append(None)
            continue
        near = outlines.iloc[hits]
        which.append(near.distance(p).idxmin())
    sharing = pd.Series([w for w in which if w is not None]).value_counts()
    areas = []
    for w in which:
        if w is None:
            areas.append(None)
            continue
        floors = outlines.at[w, 'levels']
        floors = default_levels if pd.isna(floors) else floors
        sqft = outlines.geometry[w].area * 10.7639 * floors / sharing[w]
        areas.append(round(sqft))
    return areas
