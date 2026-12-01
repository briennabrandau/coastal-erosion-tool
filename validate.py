"""Checks an area spreadsheet before the engine runs, with plain-language messages.

check_area(file) returns two lists: problems (the tool can't run until these are fixed)
and warnings (it can run, but the numbers look unusual and are worth a second look).
"""
import pandas as pd

from engine import CLIFF_COLUMN, RATE_COLUMN

# Every setting the engine needs, with the range a sensible value falls in.
# (setting, lowest sensible, highest sensible)
SETTINGS = [
    ('erosion_rate', 0.01, 30), ('erosion_starts', 1990, 2100), ('length_ft', 1, 200_000),
    ('street_distance_ft', 0, 10_000), ('infra_cost_per_ft', 0, 50_000),
    ('revetment_per_ft', 0, 100_000), ('seawall_per_ft', 0, 200_000),
    ('demo_armor_per_ft', 0, 20_000), ('demo_per_sqft', 0, 500), ('default_sqft', 100, 1_000_000),
    ('rebuild_every', 1, 100), ('retreat_lead_years', 0, 50), ('buyout_premium', 0, 2),
    ('repair_per_storm', 0, 1e9), ('years_between_storms', 1, 100), ('repair_growth', 0, 0.5),
    ('beach_width_ft', 0, 5_000), ('beach_erosion_rate', 0.01, 50), ('beach_visits', 0, 1e8),
    ('value_per_visit', 0, 500),
]
PROPERTY_COLUMNS = ['Name', 'Value ($)', 'Distance (ft)']


def check_area(file):
    problems, warnings = [], []
    try:
        sheets = pd.read_excel(file, sheet_name=None)
    except Exception as error:
        return [f"This isn't a readable Excel file. Start from the blank template (.xlsx). "
                f"(Details: {type(error).__name__}: {error})"], []

    for sheet in ['Settings', 'Properties']:
        if sheet not in sheets:
            problems.append(f"Missing the '{sheet}' sheet. Start from the blank template.")
    if problems:
        return problems, warnings

    # Settings: present, a number, and in a sensible range
    table = sheets['Settings']
    if not {'Setting', 'Value'} <= set(table.columns):
        return ["The Settings sheet needs 'Setting' and 'Value' columns (see the template)."], []
    s = dict(zip(table['Setting'], table['Value']))
    if pd.isna(s.get('area_name')):
        problems.append("Settings: area_name is blank. Give this stretch of coast a name.")
    for key, low, high in SETTINGS:
        value = pd.to_numeric(s.get(key), errors='coerce')
        if key not in s or pd.isna(value):
            problems.append(f"Settings: {key} is blank or not a number.")
        elif not low <= value <= high:
            warnings.append(f"Settings: {key} = {value:,g} is outside the usual range "
                            f"({low:,g} to {high:,g}). Double-check it.")

    # Properties: needed columns, numbers in them, at least one home
    props = sheets['Properties']
    missing = [c for c in PROPERTY_COLUMNS if c not in props]
    if missing:
        problems.append(f"Properties: missing column(s) {', '.join(missing)}.")
        return problems, warnings
    props = props.dropna(subset=['Value ($)'])
    if props.empty:
        problems.append("Properties: no homes listed. Add at least one row with a Value ($).")
    for _, row in props.iterrows():
        name = row['Name'] if pd.notna(row['Name']) else '(unnamed row)'
        value = pd.to_numeric(row['Value ($)'], errors='coerce')
        distance = pd.to_numeric(row['Distance (ft)'], errors='coerce')
        if pd.isna(value) or value <= 0:
            problems.append(f"{name}: Value ($) must be a number above 0.")
        cliff = pd.to_numeric(row.get(CLIFF_COLUMN), errors='coerce')
        if pd.isna(distance) and pd.isna(cliff):
            problems.append(f"{name}: Distance (ft) is blank. Measure it, or use 'Fill in "
                            "distances' to look it up from the address.")
        elif distance <= 0:
            warnings.append(f"{name}: Distance is {distance:g} ft, so it's treated as lost "
                            "right away. Check that's right.")
        if RATE_COLUMN in props:
            rate = pd.to_numeric(row[RATE_COLUMN], errors='coerce')
            if pd.notna(rate) and rate > 30:
                warnings.append(f"{name}: erosion rate {rate:g} ft/yr is unusually fast. "
                                "Check the address was found in the right place.")
    return problems, warnings
