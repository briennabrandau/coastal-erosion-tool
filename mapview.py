"""The map: each home colored by when erosion reaches it, plus past and projected shorelines."""
import pandas as pd
import pydeck as pdk

import engine
import geo

# When each home is reached, as map colors (red = soonest)
BANDS = [
    (2050, 'Before 2050', [239, 83, 80]),
    (2075, '2050 to 2075', [255, 167, 38]),
    (2101, '2075 to 2100', [255, 224, 102]),
    (9999, 'Safe to 2100', [92, 200, 255]),
]
LINES = {   # label: (color, width in pixels)
    'old': ([140, 150, 160], 2),
    '2016': ([255, 255, 255], 3),
    '2050': ([92, 200, 255], 2),
    '2100': ([239, 83, 80], 2),
}


def band(year):
    for until, label, color in BANDS:
        if year < until:
            return label, color
    return BANDS[-1][1], BANDS[-1][2]


def home_points(props, s, coords):
    """One row per home that was found on the map."""
    rows = []
    for _, p in props.iterrows():
        lonlat = (p['Lon'], p['Lat']) if pd.notna(p.get('Lon')) else coords.get(p['Name'])
        if not lonlat:
            continue
        year = engine.year_lost(p, s)
        label, color = band(year)
        rows.append({'lon': lonlat[0], 'lat': lonlat[1], 'name': p['Name'], 'color': color,
                     'value': f"${p['Value ($)']:,.0f}", 'when': label,
                     'year': str(year) if year <= engine.END_YEAR else 'after 2100'})
    return pd.DataFrame(rows)


def shoreline_paths(points, s, regions):
    """Past shorelines and where the 2016 one would be in 2050 and 2100 at today's erosion speed."""
    near = geo.lines_near(regions, points['lon'].min(), points['lat'].min(),
                          points['lon'].max(), points['lat'].max())
    if near is None:
        return [], None
    old, new, old_year = near
    homes = geo.gpd.GeoSeries(geo.gpd.points_from_xy(points['lon'], points['lat']), crs=4326).to_crs(geo.CA_CRS)
    inland = homes.union_all().centroid
    rows = [{'label': f'{old_year} shoreline', 'kind': 'old', 'path': p} for p in geo.to_paths(old)]
    rows += [{'label': '2016 shoreline', 'kind': '2016', 'path': p} for p in geo.to_paths(new)]
    for year in (2050, 2100):
        moved = geo.shift_inland(new, engine.area_rate(s) * (year - 2016) / geo.FT_PER_M, inland)
        rows += [{'label': f'Projected {year}', 'kind': str(year), 'path': p} for p in geo.to_paths(moved)]
    for r in rows:
        r['color'], r['width'] = LINES[r['kind']]
    return rows, old_year


def other_points(others):
    """Buildings not in the area's list (from OpenStreetMap) that erosion reaches by 2100."""
    if others is None or others.empty:
        return pd.DataFrame(columns=['lon', 'lat', 'name', 'color', 'value', 'when', 'year'])
    rows = []
    for _, b in others[~others['listed']].iterrows():
        label, color = band(b['year'])
        rows.append({'lon': b['lon'], 'lat': b['lat'], 'name': b['address'] or f"Building ({b['kind']})",
                     'color': color, 'value': 'not in the list (no value)', 'when': label, 'year': str(b['year'])})
    return pd.DataFrame(rows)


def build(props, s, coords, regions, others=None):
    """Returns (pydeck map, old shoreline year) or (None, None) if no homes could be placed.
    others: extra buildings from OpenStreetMap, drawn as small outlined dots."""
    points = home_points(props, s, coords)
    if points.empty:
        return None, None
    paths, old_year = shoreline_paths(points, s, regions)
    # Lines are drawn as short straight segments (LineLayer), which renders reliably everywhere
    segments = [{'s': a, 't': b, 'color': r['color'], 'width': r['width'], 'label': r['label']}
                for r in paths for a, b in zip(r['path'], r['path'][1:])]
    layers = [
        pdk.Layer('LineLayer', segments, get_source_position='s', get_target_position='t',
                  get_color='color', get_width='width', pickable=True),
        pdk.Layer('ScatterplotLayer', other_points(others), get_position='[lon, lat]', get_line_color='color',
                  filled=False, stroked=True, line_width_min_pixels=2, get_radius=5, radius_min_pixels=3,
                  radius_max_pixels=8, pickable=True),
        pdk.Layer('ScatterplotLayer', points, get_position='[lon, lat]', get_fill_color='color',
                  get_line_color=[5, 13, 23], line_width_min_pixels=1, stroked=True,
                  get_radius=9, radius_min_pixels=5, radius_max_pixels=14, pickable=True),
    ]
    view = pdk.ViewState(longitude=points['lon'].mean(), latitude=points['lat'].mean(), zoom=15.5, pitch=0)
    tooltip = {'html': '<b>{name}</b><br/>{value}<br/>Reached: {year}<br/>{label}',
               'style': {'backgroundColor': '#0a1726', 'color': '#e4edf6', 'fontSize': '12px'}}
    return pdk.Deck(layers=layers, initial_view_state=view, map_style='dark', tooltip=tooltip), old_year
