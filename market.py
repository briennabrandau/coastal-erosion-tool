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
