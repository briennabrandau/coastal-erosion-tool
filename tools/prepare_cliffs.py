"""Shrinks the USGS cliff files (Open-File Report 2007-1112) to what the tool needs.

Download NCal.zip, CCal.zip and SCal.zip from https://pubs.usgs.gov/of/2007/1112/ and unzip them.
Then run:  python tools/prepare_cliffs.py <folder with the unzipped files>
It writes, for each region, into cliffs/:
  <region>_edge.shp   the modern cliff edge (from 1998-2002 lidar), with its survey year
  <region>_rates.shp  the shore-normal transects, with the cliff retreat rate (EPR, meters per year)
"""
import glob
import os
import sys

import geopandas as gpd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, 'cliffs')


def prepare(folder):
    os.makedirs(OUT, exist_ok=True)
    for region in ['socal', 'cencal', 'norcal']:
        edges = [f for f in glob.glob(os.path.join(folder, '**', f'{region}*.shp'), recursive=True)
                 if os.path.basename(f)[len(region):len(region) + 2] in ('19', '20')]
        transects = glob.glob(os.path.join(folder, '**', f'{region}_transects.shp'), recursive=True)
        if not edges or not transects:
            print(f'{region}: not found, skipped')
            continue
        modern = max(edges, key=lambda f: os.path.basename(f))     # the 1998/2002 one sorts after the 1930s one
        edge = gpd.read_file(modern)
        edge['year'] = edge['DATE_'].astype(str).str[-4:].astype(int)
        edge[['year', 'geometry']].to_file(os.path.join(OUT, f'{region}_edge.shp'))
        rates = gpd.read_file(transects[0])
        rates[['EPR', 'geometry']].to_file(os.path.join(OUT, f'{region}_rates.shp'))
        print(f'{region}: {os.path.basename(modern)} ({len(edge)} lines), {len(rates)} transects')


if __name__ == '__main__':
    prepare(sys.argv[1])
