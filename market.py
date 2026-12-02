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


def house_values(sizes, low, mid, high):
    """Values for the houses on a street from Zillow's three tiers for their ZIP code, by size.

    Houses are ranked by size (floor area or lot): the smallest get the low-tier typical value, the
    middle one the middle tier, the largest third the high tier, in a smooth line between. Within the
    largest third, bigger homes go above the high tier by the square root of their size compared with
    the smallest of that third, up to 2x, since the top tier is itself a typical (middle) value of the priciest homes.
    sizes: list of numbers or None. Returns a list of values (None where the size is unknown)."""
    known = sorted(x for x in sizes if x)
    if not known:
        return [None] * len(sizes)
    rank = lambda x: known.index(x) / max(len(known) - 1, 1)   # 0 = smallest, 1 = largest
    top = [x for x in known if rank(x) >= 2 / 3] or known[-1:]
    top_start = min(top)
    out = []
    for x in sizes:
        if not x:
            out.append(None)
            continue
        p = rank(x)
        if p <= 0.5:
            value = low + (mid - low) * p / 0.5
        else:
            value = mid + (high - mid) * min((p - 0.5) / (1 / 6), 1)   # reaches the high tier at 2/3
        if p >= 2 / 3:
            value = high * min(max((x / top_start) ** 0.5, 1.0), 2.0)
        out.append(round(value, -3))
    return out
