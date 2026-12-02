"""Prints what the statewide parcel map returns for a street (for debugging searches)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import parcels
street, city, county = sys.argv[1].split('|')
base = parcels._quote(parcels.street_base(street))
for where in [f"UPPER(SITE_CITY) LIKE '{city.upper()}%'", f"UPPER(COUNTYNAME) LIKE '{county.upper()}%'"]:
    q = f"(UPPER(SITE_ADDR) LIKE '% {base} %' OR UPPER(SITE_ADDR) LIKE '% {base}') AND {where}"
    try:
        feats = parcels._query(q, parcels.STATE_SERVICE, parcels.STATE_FIELDS)
        print(where, '->', len(feats), [f['attributes'] for f in feats[:3]])
    except Exception as e:
        print(where, '-> ERROR', e)
r = parcels.requests.get(parcels.STATE_SERVICE, timeout=60, params={'where': f"UPPER(SITE_ADDR) LIKE '%{base}%'", 'outFields': 'SITE_ADDR,SITE_CITY,COUNTYNAME', 'returnGeometry': 'false', 'f': 'json', 'resultRecordCount': 5})
print('any city:', r.json().get('features', r.json())[:5] if isinstance(r.json().get('features'), list) else r.json())
