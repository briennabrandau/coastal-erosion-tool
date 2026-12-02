"""Market values for homes the county doesn't value online, filled in automatically.

Two sources, best first:
1. RentCast's value estimate (one market estimate per address, like the "est." price on listing sites).
   Used only when a RentCast API key is saved in the app's secrets as RENTCAST_API_KEY.
   The free plan allows 50 lookups a month, so results are remembered and each home is looked up once.
2. Zillow's typical home value for the home's ZIP code (the Zillow Home Value Index, free, monthly).
   Not house by house, but real market data, and it needs no key.
"""
import csv
import io
import os

import requests

RENTCAST_URL = 'https://api.rentcast.io/v1/avm/value'
MAX_LOOKUPS = 60   # per search, so one long street can't use up a month of lookups
# Zillow's ZIP code file. The name has changed over the years, so try each in turn.
REDFIN_ZIP_URL = ('https://redfin-public-data.s3.us-west-2.amazonaws.com/redfin_market_tracker/'
                  'zip_code_market_tracker.tsv000.gz')
# Zillow's typical value by ZIP for single-family homes and for condos (same naming as the all-homes file)
ZILLOW_KIND_URLS = {
    'house': 'https://files.zillowstatic.com/research/public_csvs/zhvi/Zip_zhvi_uc_sfr_tier_0.33_0.67_sm_sa_month.csv',
    'condo': 'https://files.zillowstatic.com/research/public_csvs/zhvi/Zip_zhvi_uc_condo_tier_0.33_0.67_sm_sa_month.csv',
    # the typical value of the cheapest and the priciest third of single-family homes in each ZIP
    'house_low': 'https://files.zillowstatic.com/research/public_csvs/zhvi/Zip_zhvi_uc_sfr_tier_0.0_0.33_sm_sa_month.csv',
    'house_high': 'https://files.zillowstatic.com/research/public_csvs/zhvi/Zip_zhvi_uc_sfr_tier_0.67_1.0_sm_sa_month.csv',
}
ZILLOW_ZIP_URLS = [
    'https://files.zillowstatic.com/research/public_csvs/zhvi/Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv',
    'https://files.zillowstatic.com/research/public_v2/zhvi/Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_mon.csv',
]


def rentcast_key(secrets=None):
    """The RentCast key from the app's secrets or the environment, or None."""
    try:
        if secrets is not None and secrets.get('RENTCAST_API_KEY'):
            return secrets['RENTCAST_API_KEY']
    except Exception:   # no secrets file
        pass
    return os.environ.get('RENTCAST_API_KEY')


def rentcast_value(address, key):
    """RentCast's market estimate for one full address ('4930 Cliff Dr, Capitola, CA 95010'), or None."""
    r = requests.get(RENTCAST_URL, params={'address': address}, headers={'X-Api-Key': key,
                     'Accept': 'application/json'}, timeout=20)
    if r.status_code != 200:
        return None
    price = r.json().get('price')
    return float(price) if price else None


def zip_values_for(url, state='CA'):
    """{ZIP: latest typical value} from one Zillow ZIP file."""
    with requests.get(url, stream=True, timeout=(10, 120)) as r:
        r.raise_for_status()
        return parse_zip_file((line.decode('utf-8', 'replace') for line in r.iter_lines()), state)


def redfin_ppsf(state='CA'):
    """{ZIP: median sale price per square foot, latest month} for one state, from Redfin's free
    ZIP code market tracker (a large file, read line by line keeping one state and 'All Residential')."""
    import gzip
    with requests.get(REDFIN_ZIP_URL, stream=True, timeout=(10, 300)) as r:
        r.raise_for_status()
        r.raw.decode_content = True
        lines = (line.decode('utf-8', 'replace') for line in gzip.GzipFile(fileobj=r.raw))
        return parse_redfin(lines, state)


def parse_redfin(lines, state='CA'):
    """Redfin market tracker lines (tab-separated) -> {ZIP: median $/sq ft in the latest month}."""
    reader = csv.reader(lines, delimiter='\t')
    header = [h.strip().strip('"').lower() for h in next(reader)]
    col = {name: header.index(name) for name in ('period_begin', 'region', 'state_code', 'property_type',
                                                  'median_ppsf')}
    latest = {}
    for row in reader:
        try:
            if row[col['state_code']] != state or row[col['property_type']] != 'All Residential':
                continue
            ppsf = row[col['median_ppsf']]
            if not ppsf:
                continue
            zip_code = row[col['region']].split(':')[-1].strip()[:5]
            period = row[col['period_begin']]
            if zip_code not in latest or period > latest[zip_code][0]:
                latest[zip_code] = (period, float(ppsf))
        except (IndexError, ValueError):
            continue
    return {z: round(v) for z, (_, v) in latest.items()}


def zip_values(state='CA'):
    """{ZIP code: latest typical home value} for one state, from Zillow's free ZIP code file.

    The file covers the whole country (tens of MB), so it's read line by line keeping one state."""
    last_error = None
    for url in ZILLOW_ZIP_URLS:
        try:
            with requests.get(url, stream=True, timeout=(10, 120)) as r:
                r.raise_for_status()
                lines = (line.decode('utf-8', 'replace') for line in r.iter_lines())
                return parse_zip_file(lines, state)
        except Exception as error:
            last_error = error
    raise RuntimeError(f"couldn't download Zillow's ZIP code values ({last_error})")


def parse_zip_file(lines, state='CA'):
    """Zillow ZIP code CSV lines -> {ZIP: latest value} for one state."""
    reader = csv.reader(lines)
    header = next(reader)
    zip_col, state_col = header.index('RegionName'), header.index('State')
    first_month = next(i for i, h in enumerate(header) if h[:2] in ('19', '20'))
    out = {}
    for row in reader:
        if len(row) <= state_col or row[state_col] != state:
            continue
        values = [v for v in row[first_month:] if v]
        if values:
            out[row[zip_col].zfill(5)] = round(float(values[-1]))
    return out


def parse_zip_text(text, state='CA'):
    return parse_zip_file(io.StringIO(text), state)


def size_factors(names, lot_sqft):
    """How much more or less than the ZIP's typical home each one is likely worth, from lot size.

    Bigger lots are usually worth more, but not proportionally, so the factor is the square root of
    (this lot / the middle lot), kept between 0.35x and 4x. Apartments and condos at one address share
    their lot, so each unit gets its share of it, and units are compared with other units and houses with
    other houses (a few tiny condo shares would otherwise make every house look huge).
    Returns a list of factors (1.0 where size is unknown)."""
    import statistics
    import values
    buildings = [values.without_unit(n) for n in names]
    is_unit = [values.normalize(n) != b for n, b in zip(names, buildings)]
    sharing = {b: buildings.count(b) for b in buildings}
    per_home = [(a / sharing[b]) if a and a > 0 else None for a, b in zip(lot_sqft, buildings)]
    factors = [1.0] * len(per_home)
    for kind in (True, False):
        known = [x for x, u in zip(per_home, is_unit) if x and u == kind]
        if len(known) < 3:
            continue
        middle = statistics.median(known)
        for i, (x, u) in enumerate(zip(per_home, is_unit)):
            if x and u == kind:
                factors[i] = min(max((x / middle) ** 0.5, 0.35), 4.0)
    return factors
