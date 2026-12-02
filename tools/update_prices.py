"""Downloads the free price data once and saves California's ZIP codes as small CSV files in data/.

Run by GitHub Actions every month (.github/workflows/prices.yml), so the app reads small local files
instead of downloading Redfin's and Zillow's national files (hundreds of MB) while someone waits.
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import market  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')


def save(name, table, column):
    with open(os.path.join(OUT, name), 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['zip', column])
        writer.writerows(sorted(table.items()))
    print(f'{name}: {len(table)} ZIP codes')


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    jobs = [('ca_zip_price_per_sqft.csv', 'redfin_median_ppsf', lambda: market.redfin_ppsf('CA')),
            ('ca_zip_typical_home.csv', 'zillow_typical_value', lambda: market.zip_values('CA')),
            ('ca_zip_typical_house.csv', 'zillow_typical_value',
             lambda: market.zip_values_for(market.ZILLOW_KIND_URLS['house'])),
            ('ca_zip_typical_condo.csv', 'zillow_typical_value',
             lambda: market.zip_values_for(market.ZILLOW_KIND_URLS['condo'])),
            ('ca_zip_typical_house_low.csv', 'zillow_typical_value',
             lambda: market.zip_values_for(market.ZILLOW_KIND_URLS['house_low'])),
            ('ca_zip_typical_house_high.csv', 'zillow_typical_value',
             lambda: market.zip_values_for(market.ZILLOW_KIND_URLS['house_high']))]
    for name, column, load in jobs:
        try:
            save(name, load(), column)
        except Exception as error:   # keep going: one source failing shouldn't stop the others
            print(f'{name}: FAILED ({error})')
