"""Checks that the engine's math and known results don't change by accident.

Run with:  python -m pytest tests
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from engine import erosion_rate_at, load_area, present_value, run_scenario, year_reached  # noqa: E402

AREAS = os.path.join(os.path.dirname(__file__), '..', 'areas')


def test_present_value_by_hand():
    # $1,000 lost 20 years from now at 3% is worth 1000 / 1.03^20 today
    assert present_value(1000, 2046, 0.03) == pytest.approx(553.68, abs=0.01)


def test_year_reached_by_hand():
    # 150 ft away, coast moving 5 ft/yr, measured from 2016 -> reached in 2046
    assert year_reached(150, 5.0, 2016) == 2046


def test_home_rate_falls_back_to_area_rate():
    s = {'erosion_rate': 5.0}
    assert erosion_rate_at({'Erosion rate (ft/yr)': 3.2}, s) == 3.2       # home's own rate
    assert erosion_rate_at({'Erosion rate (ft/yr)': None}, s) == 5.0      # blank -> area rate
    assert erosion_rate_at({'Erosion rate (ft/yr)': -2.0}, s) == 5.0      # held by armor -> area rate
    assert erosion_rate_at({'Erosion rate (ft/yr)': 3.2}, {**s, 'erosion_factor': 1.5}) == pytest.approx(4.8)


# Known results (Dec 21, 2026: per-home rates; Esplanade uses cliff-edge distances, no setback).
# If one changes, the math changed.
KNOWN_RESULTS = {
    'Esplanade_inputs.xlsx':   {'Do nothing': 84_580_287, 'Rock revetment': 48_550_298, 'headline': 'Rock revetment'},
    'Beach_Blvd_inputs.xlsx':  {'Do nothing': 9_493_619, 'Managed retreat': 9_887_807, 'headline': 'Wait and monitor'},
    'Broad_Beach_inputs.xlsx': {'Do nothing': 218_559_504, 'Rock revetment': 116_927_644, 'headline': 'Rock revetment'},
}


@pytest.mark.parametrize('file', KNOWN_RESULTS)
def test_known_results(file):
    _, props, settings = load_area(os.path.join(AREAS, file))
    result = run_scenario(props, settings)
    expected = KNOWN_RESULTS[file]
    assert result['headline'] == expected['headline']
    for option, cost in expected.items():
        if option != 'headline':
            assert result['totals'][option] == pytest.approx(cost, abs=1)


def test_backtest_by_hand():
    import pandas as pd
    from backtest import backtest_rate
    props = pd.DataFrame({'Name': ['A', 'B', 'Armored'], 'Erosion rate (ft/yr)': [4.0, 2.0, -1.0]})
    t = backtest_rate(props, old_rate=2.0, start_year=1998, end_year=2016)
    assert list(t['Name']) == ['A', 'B']                 # armored spot skipped
    assert list(t['Predicted retreat (ft)']) == [36, 36]  # 2 ft/yr x 18 years
    assert list(t['Actual / predicted']) == [2.0, 1.0]


def test_cliff_edge_distance_is_used_when_given():
    from engine import year_lost
    s = {'erosion_rate': 5.0, 'erosion_starts': 2016}
    home = {'Distance (ft)': 200, 'Erosion rate (ft/yr)': 5.0, 'Distance to cliff edge (ft)': 40}
    assert year_lost(home, s) == 2026 + 8                                    # 40 ft / 5 from today
    assert year_lost({**home, 'Distance to cliff edge (ft)': None}, s) == 2016 + 40  # shoreline


def test_street_cliff_distance_is_used_when_given():
    from engine import street_distance_and_start
    s = {'street_distance_ft': 170, 'erosion_starts': 2016}
    assert street_distance_and_start(s) == (170, 2016)
    assert street_distance_and_start({**s, 'street_cliff_distance_ft': 60}) == (60, 2026)


def test_sand_and_phased_plan():
    from engine import best_pathway, sand_costs, with_defaults
    s = with_defaults({'nourish_per_ft': 1000, 'nourish_every': 10, 'length_ft': 100})
    costs = sand_costs(s, until=2050)
    assert list(costs[costs > 0].index) == [2026, 2036, 2046]     # every 10 years, before 2050
    assert costs.sum() == 3 * 1000 * 100
    _, props, settings = load_area(os.path.join(AREAS, 'Broad_Beach_inputs.xlsx'))
    plan = best_pathway(props, settings)
    assert 2031 <= plan['switch_year'] <= 2095


def test_county_parcel_to_home():
    from parcels import county_style, to_home
    assert county_style('Broad Beach Road') == 'BROAD BEACH RD'
    feature = {'attributes': {'SitusAddress': '31016 BROAD BEACH RD', 'Roll_LandValue': 4_000_000,
                              'Roll_ImpValue': 1_000_000, 'Roll_Year': '2026', 'Units1': 1, 'SQFTmain1': 3200},
               'geometry': {'rings': [[[-118.86, 34.03], [-118.859, 34.03], [-118.859, 34.031], [-118.86, 34.031]]]}}
    home = to_home(feature)
    assert home['Name'] == '31016 Broad Beach Rd'
    assert home['Value ($)'] == 5_000_000 and home['Square feet'] == 3200 and home['Housing units'] == 1
    assert abs(home['Lon'] + 118.8595) < 1e-6
    assert to_home({'attributes': {'Roll_ImpValue': 0}, 'geometry': None}) is None   # empty lot


def test_cosmos_projection_at_esplanade():
    # 310 Esplanade, Pacifica: shoreline retreat should grow with more sea-level rise
    import cosmos
    data = cosmos.load(os.path.join(os.path.dirname(__file__), '..', 'cosmos'))
    lon, lat = -122.49305611445043, 37.65377924678454
    r50, r100, r200 = (cosmos.rate_ft_per_year(data, lon, lat, cm) for cm in (50, 100, 200))
    assert 0 < r50 < r100 < r200 < 10
    assert cosmos.rate_ft_per_year(data, -100.0, 40.0, 100) is None   # far from the coast


def test_whole_coast_building_count():
    # Fake buildings near 310 Esplanade: one 50 ft from the shoreline (reached), one 2,000 ft inland (not)
    import pandas as pd
    import buildings
    import geo
    _, props, s = load_area(os.path.join(AREAS, 'Esplanade_inputs.xlsx'))
    regions = geo.load_shorelines(os.path.join(os.path.dirname(__file__), '..', 'shorelines'))
    pin = (-122.49305611445043, 37.65377924678454)

    def fake_fetch(south, west, north, east):
        return pd.DataFrame([
            {'lon': -122.4932, 'lat': 37.6532, 'kind': 'house', 'units': None, 'address': 'near'},
            {'lon': -122.4860, 'lat': 37.6538, 'kind': 'house', 'units': None, 'address': 'far'}])
    found = buildings.reached_by_2100(props, s, {'310 Esplanade': pin}, regions, fetcher=fake_fetch)
    assert list(found['address']) == ['near']
    households, others, _ = buildings.household_count(found, listed_households=10)
    assert households == 11 and others == 1


def test_street_pattern_matches_both_spellings():
    import re
    from buildings import street_pattern
    pattern = street_pattern('Cliff Dr')
    assert re.match(pattern, 'Cliff Drive', re.I) and re.match(pattern, 'cliff dr', re.I)
    assert not re.match(pattern, 'Cliffwood Avenue', re.I)


def test_statewide_parcels(monkeypatch):
    """The statewide parcel search matches the street name without its suffix and falls back to county."""
    import parcels
    assert parcels.street_base('Cliff Drive') == 'CLIFF'
    assert parcels.street_base('Broad Beach Rd.') == 'BROAD BEACH'
    calls = []

    def fake(where, service, fields):
        calls.append(where)
        if 'COUNTYNAME' not in where:
            return []      # nothing inside city limits
        return [{'attributes': {'SITE_ADDR': '100 CLIFF DR', 'LATITUDE': 36.97, 'LONGITUDE': -121.95}},
                {'attributes': {'SITE_ADDR': None, 'LATITUDE': 36.97, 'LONGITUDE': -121.95}}]
    monkeypatch.setattr(parcels, '_query', fake)
    homes = parcels.homes_statewide('Cliff Dr', 'Capitola', 'Santa Cruz County')
    assert len(calls) == 2 and "LIKE '% CLIFF %'" in calls[0] and "'SANTA CRUZ%'" in calls[1]
    assert [h['Name'] for h in homes] == ['100 Cliff Dr'] and homes[0]['Housing units'] == 1


def test_pasted_values():
    """Values copied from a real estate page are matched to the homes in the table."""
    import values
    text = """4930 Cliff Dr
Capitola, CA 95010
est. $4,500,000
Off Market
4800 Opal Cliff Dr Apt 204
Capitola, CA 95010
Off Market
4800 Opal Cliff Dr Apt 101  est. $727,700
Sold
4800 Opal Cliff Dr Apt 102 est. $559,300
4800 Opal Cliff Dr Apt 103 est. $3,775/mo
4960 Cliff Dr Apt 1 est. $1,180,100"""
    pasted = values.parse(text)
    assert pasted['4930 CLIFF DR'] == 4_500_000
    assert '4800 OPAL CLIFF DR APT 204' not in pasted            # no price listed
    assert '4800 OPAL CLIFF DR APT 103' not in pasted            # a rent, not a value
    got = values.match(['4930 Cliff Drive', '4800 Opal Cliff Dr', '4960 Cliff Dr Apt 1', '1 Nowhere Rd'], pasted)
    assert got == {'4930 Cliff Drive': 4_500_000, '4800 Opal Cliff Dr': 727_700 + 559_300,
                   '4960 Cliff Dr Apt 1': 1_180_100}


def test_zillow_zip_file():
    """Zillow's ZIP code file -> the latest typical value per ZIP, for one state."""
    import market
    text = ('RegionID,SizeRank,RegionName,RegionType,StateName,State,City,Metro,CountyName,2026-09-30,2026-10-31\n'
            '1,1,95010,zip,CA,CA,Capitola,Santa Cruz,Santa Cruz County,1500000.5,1525000.2\n'
            '2,2,10001,zip,NY,NY,New York,NYC,New York County,900000,910000\n'
            '3,3,93001,zip,CA,CA,Ventura,Oxnard,Ventura County,800000,\n')
    assert market.parse_zip_text(text) == {'95010': 1525000, '93001': 800000}


def test_size_factors():
    """Bigger lots get more than the ZIP's typical value; condo units share their building's lot."""
    import market
    f = market.size_factors(["1 A St", "2 A St", "3 A St", "9 B St Apt 1", "9 B St Apt 2", "5 A St", "7 C St Apt 1"],
                            [5000, 5000, 20000, 8000, 8000, None, 2000])
    assert f[0] == 1.0 and abs(f[2] - 2.0) < 1e-9          # 4x the lot -> 2x the value
    assert abs(f[3] - (4000 / 4000) ** 0.5) < 1e-9         # units: half the building's lot, vs other units
    assert abs(f[6] - (2000 / 4000) ** 0.5) < 1e-9
    assert f[5] == 1.0                                     # unknown size: typical value


def test_statewide_cliffs():
    """USGS cliff edges: a Capitola bluff home gets a cliff distance; a beach home and a gap in the map don't."""
    import cliffs
    import geo
    data = cliffs.load(os.path.join(AREAS, '..', 'cliffs'))
    regions = geo.load_shorelines(os.path.join(AREAS, '..', 'shorelines'))
    shore = lambda lon, lat: geo.measure(regions, lon, lat)[0]
    distance, rate = cliffs.cliff_at(data, -121.9655, 36.9625, shore)       # Opal Cliff Dr, Capitola
    assert 40 < distance < 80 and 0 <= rate < 1
    assert cliffs.cliff_at(data, -118.848, 34.0335, shore) is None          # Broad Beach: a beach, no cliff
    assert cliffs.cliff_at(data, -122.49306, 37.65378, shore) is None       # Esplanade: gap in the 1998 map


def test_house_values_and_floor_area():
    """Houses are placed along Zillow's low/middle/high values by size; outlines -> floor area."""
    import buildings
    import geo
    import market
    import pandas as pd
    from shapely.geometry import Polygon
    v = market.house_values([1000, 2000, 3000, 4000, 9000, None], 1_000_000, 1_500_000, 2_000_000)
    assert v[0] == 1_000_000 and v[5] is None
    assert v[0] < v[1] < v[2] <= v[3] < v[4] <= 4_000_000
    # a 10 m x 10 m building (about 1,076 sq ft a floor), 2 floors, shared by two units
    box = geo.gpd.GeoSeries([Polygon([(0, 0), (10, 0), (10, 10), (0, 10)])], crs=geo.CA_CRS)
    outlines = geo.gpd.GeoDataFrame({'levels': [None]}, geometry=box, crs=geo.CA_CRS)
    center = box.centroid.to_crs(4326).iloc[0]
    homes = pd.DataFrame({'Lon': [center.x, center.x, center.x + 0.01], 'Lat': [center.y] * 3})
    sizes = buildings.floor_area_sqft(homes, outlines)
    assert sizes[0] == sizes[1] == round(100 * 10.7639 * 2 / 2) and sizes[2] is None


def test_bluff_from_elevation():
    """The bluff top is where the ground starts dropping steeply; beaches and gentle slopes aren't cliffs.
    Profile shaped like 539 Esplanade (lidar, Dec 2026): flat at ~24 m, cliff face from 42 m out.
    The hand measurement in Google Maps was 139 ft (42.5 m)."""
    import bluff
    distances = list(range(0, 92, 2))
    esplanade = [24.2 if d <= 42 else max(24.2 - (d - 42) * 1.4, 1.0) for d in distances]
    edge, height = bluff.find_edge(distances, esplanade)
    assert 40 <= edge <= 44 and height > 20
    beach = [5.5 - d * 0.1 for d in range(0, 50, 2)]          # Broad Beach: gentle slope to the water
    assert bluff.find_edge(list(range(0, 50, 2)), beach) is None


def test_hillside_is_not_a_sea_cliff():
    """A home on a hill above the road (Broad Beach Rd, inland side): the steep drop ends at the road,
    well above the beach, so it isn't a sea cliff. A real bluff's foot is at the beach."""
    import bluff
    d = list(range(0, 120, 2))
    hill = [30 if x < 20 else max(30 - (x - 20) * 1.0, 12) if x < 50 else 12 - (x - 50) * 0.12 for x in d]
    assert bluff.find_edge(d, hill) is None
    capitola = [21.1 if x <= 24 else max(21.1 - (x - 24) * 2.0, 2.6 - (x - 34) * 0.04) for x in d][:44]
    edge, height = bluff.find_edge(d[:44], capitola)
    assert 18 <= edge <= 26 and height > 15    # within a few meters of where the face starts (24 m)


def test_armoring_in_front():
    """A wall on the line from a home to the water protects it; one off to the side doesn't."""
    import armor
    import geo
    import geopandas as gpd
    from shapely.geometry import LineString, Point
    regions = geo.load_shorelines(os.path.join(AREAS, '..', 'shorelines'))
    lon, lat = -121.957643, 36.968185                                    # 4800 Opal Cliff Dr, Capitola
    home = gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(geo.CA_CRS).iloc[0]
    shore = min(regions, key=lambda r: home.distance(r[2]))[2]
    from shapely.ops import nearest_points
    edge = nearest_points(shore, home)[0]
    mid = Point((home.x + edge.x) / 2, (home.y + edge.y) / 2)
    walls = gpd.GeoDataFrame({'TypShrPar': ['Revetment', 'Seawall'], 'MatPri': ['Rock', 'Concrete'], 'Condition': [None, None]},
                             geometry=[LineString([(mid.x - 20, mid.y), (mid.x + 20, mid.y)]),
                                       LineString([(mid.x + 500, mid.y), (mid.x + 540, mid.y)])], crs=geo.CA_CRS)
    assert armor.protecting(walls, regions, lon, lat) == 'Revetment (rock)'
    assert armor.protecting(walls.iloc[[1]], regions, lon, lat) is None


def test_street_matching():
    """Searching Cliff Dr shouldn't pull in Opal Cliff Dr, and Neptune Ave shouldn't pull in Neptune Pl."""
    import parcels
    assert parcels.on_this_street('4930 Cliff Dr', 'Cliff Dr')
    assert not parcels.on_this_street('4800 Opal Cliff Dr Apt 1', 'Cliff Dr')
    assert parcels.on_this_street('602-4 Neptune Ave', 'Neptune Avenue')
    assert not parcels.on_this_street('6921 Neptune Pl', 'Neptune Ave')


def test_no_crash_or_nan_on_odd_inputs():
    """Zero or missing rates, values and distances never crash or produce nan/inf in the answer."""
    import math
    import engine
    name, props, s = engine.load_area(os.path.join(AREAS, 'Beach_Blvd_inputs.xlsx'))
    odd = props.copy()
    odd.loc[0, 'Value ($)'] = float('nan')
    odd.loc[1, 'Distance (ft)'] = float('nan')
    for change in [{'erosion_rate': 0}, {'beach_erosion_rate': 0}, {'beach_erosion_rate': float('nan')},
                   {'erosion_rate': 0.01, 'erosion_starts': 2100}, {'rebuild_every': 0}]:
        r = engine.run_scenario(odd, {**s, **change})
        assert all(math.isfinite(v) for v in r['totals']) and 'nan' not in r['detail'] and 'inf' not in r['detail']
        sens = engine.sensitivity(odd, {**s, **change})
        assert not sens['Gap'].str.contains('inf|nan').any()


def test_revetment_face_is_not_a_cliff():
    """A low 'cliff' with a mapped wall in front is the wall itself (St. Malo); a tall armored bluff stays."""
    import geo
    import pandas as pd
    props = pd.DataFrame({'Armoring': ['Revetment (rock)', 'Revetment (rock)', None],
                          'Distance to cliff edge (ft)': [55.4, 80.0, 40.0],
                          'Cliff height (ft)': [15.0, 65.0, 12.0],
                          'Erosion rate (ft/yr)': [0.4, 1.2, 0.9],
                          'Shoreline rate (ft/yr)': [0.3, 0.5, 0.2]})
    out = geo.not_a_cliff(props)
    assert pd.isna(out.at[0, 'Distance to cliff edge (ft)']) and out.at[0, 'Erosion rate (ft/yr)'] == 0.3
    assert out.at[1, 'Distance to cliff edge (ft)'] == 80.0     # tall armored bluff keeps its edge
    assert out.at[2, 'Distance to cliff edge (ft)'] == 40.0     # no wall: a small bluff is still a bluff
