"""Prints the data file links on Redfin's Data Center pages (to find the ZIP code file when it moves)."""
import re
import requests

for page in ['https://www.redfin.com/news/data-center/downloads/', 'https://www.redfin.com/news/data-center/']:
    try:
        html = requests.get(page, timeout=30, headers={'User-Agent': 'Mozilla/5.0'}).text
        for link in sorted(set(re.findall(r'https?://[^"\'\s<>]+?\.(?:gz|csv|tsv|zip)[^"\'\s<>]*', html))):
            print(link)
    except Exception as error:
        print(page, error)
for url in ['https://redfin-public-data.s3.us-west-2.amazonaws.com/redfin_market_tracker/zip_code_market_tracker.tsv000.gz',
            'https://redfin-public-data.s3.us-west-2.amazonaws.com/?prefix=redfin_market_tracker/']:
    r = requests.get(url, timeout=30, stream=True)
    print(url, r.status_code, r.headers.get('content-length'))
    if 'prefix' in url:
        print(r.text[:3000])
