"""Backtest with the 1998 lidar: find each lost building's cliff edge the way the tool does today.

The USGS cliff map has gaps (Pacifica's Esplanade, Gleason Beach). The April 1998 NASA/NOAA/USGS
lidar survey of the California coast (NOAA dataset 4, public on AWS) is the same kind of data the tool
uses now, so this measures each building's 1998 distance to the cliff edge from it.
Step 1 (this version): list what's in the dataset, to find its tile index.
"""
import os
import re

import requests

BUCKET = 'https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com'
PREFIX = 'laz/geoid18/4/'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def listing(prefix, limit=3000):
    keys, token = [], None
    while len(keys) < limit:
        params = {'list-type': 2, 'prefix': prefix}
        if token:
            params['continuation-token'] = token
        xml = requests.get(BUCKET, params=params, timeout=60).text
        keys += [(k, int(s)) for k, s in re.findall(r'<Key>(.*?)</Key>.*?<Size>(\d+)</Size>', xml, re.S)]
        token = re.search(r'<NextContinuationToken>(.*?)</NextContinuationToken>', xml)
        if not token:
            break
        token = token.group(1)
    return keys


if __name__ == '__main__':
    keys = listing(PREFIX)
    other = [k for k in keys if not k[0].endswith('.laz')]
    laz = [k for k in keys if k[0].endswith('.laz')]
    lines = [f'{len(laz)} laz files, {sum(s for _, s in laz) / 1e9:.1f} GB; other files:'] + \
            [f'{k} {s}' for k, s in other[:50]] + ['first laz:'] + [f'{k} {s}' for k, s in laz[:5]]
    os.makedirs(os.path.join(ROOT, 'results'), exist_ok=True)
    with open(os.path.join(ROOT, 'results', 'lidar_1998_listing.txt'), 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
