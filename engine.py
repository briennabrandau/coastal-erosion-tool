"""Cost engine: compares waiting, armoring and managed retreat for one stretch of coast."""
import pandas as pd

BASE_YEAR = 2026
END_YEAR = 2100
OPTIONS = ['Do nothing', 'Managed retreat', 'Rock revetment', 'Concrete seawall']
WHOLE_NUMBER_SETTINGS = ['erosion_starts', 'rebuild_every', 'retreat_lead_years']

# Sea-level scenarios scale each area's measured erosion rate (assumptions)
SCENARIO_FACTORS = {
    'Low': (1.0, 0.03),    # erosion stays at the measured rates; repairs grow 3%/yr
    'High': (1.5, 0.07),   # erosion 1.5x faster; repairs grow 7%/yr
}
RATE_COLUMN = 'Erosion rate (ft/yr)'   # optional per-home rate in the Properties sheet
CLIFF_COLUMN = 'Distance to cliff edge (ft)'   # optional; better than shoreline distance on bluffs
COST_KEYS = ['revetment_per_ft', 'seawall_per_ft', 'infra_cost_per_ft', 'repair_per_storm']


def load_area(file):
    """Read an area spreadsheet (path or uploaded file) -> (name, properties, settings)."""
    table = pd.read_excel(file, sheet_name='Settings')
    s = dict(zip(table['Setting'], table['Value']))
    for key in WHOLE_NUMBER_SETTINGS:
        s[key] = int(s[key])
    props = pd.read_excel(file, sheet_name='Properties').dropna(subset=['Value ($)'])
    for column in ['Square feet', RATE_COLUMN, CLIFF_COLUMN]:
        if column not in props:
            props[column] = None
    return s['area_name'], props.reset_index(drop=True), s


def scenario(name):
    factor, growth = SCENARIO_FACTORS[name]
    return {'erosion_factor': factor, 'repair_growth': growth}


def erosion_rate_at(home, s):
    """A home's own measured rate if it has one, otherwise the area's rate.

    Rates of zero or less (shoreline held by armor, or growing) fall back to the
    area rate, which for armored areas is the "if the wall fails" rate."""
    rate = home.get(RATE_COLUMN)
    if pd.isna(rate) or rate <= 0:
        rate = s['erosion_rate']
    return rate * s.get('erosion_factor', 1.0)


def distance_and_start(home, s):
    """How far erosion has to travel to reach a home, and the year it starts travelling.

    On a bluff, a building is condemned when the cliff edge reaches it, long before the
    waterline does (at 310 Esplanade the waterline was still ~220 ft away in 2016). So if a
    cliff-edge distance is given, use it. It's measured on today's imagery, so erosion
    counts from today (or from when the old wall fails, if that's later).
    Otherwise use the distance to the USGS 2016 shoreline, counted from erosion_starts."""
    cliff = home.get(CLIFF_COLUMN)
    if pd.notna(cliff):
        return cliff, max(s['erosion_starts'], BASE_YEAR)
    return home['Distance (ft)'], s['erosion_starts']


def street_distance_and_start(s):
    """Same idea as distance_and_start, for the street and the pipes under it."""
    cliff = s.get('street_cliff_distance_ft')
    if cliff is not None and pd.notna(cliff):
        return cliff, max(s['erosion_starts'], BASE_YEAR)
    return s['street_distance_ft'], s['erosion_starts']


def year_lost(home, s):
    distance, start = distance_and_start(home, s)
    return year_reached(distance, erosion_rate_at(home, s), start)


def scale_costs(s, factor):
    return {k: s[k] * factor for k in COST_KEYS}


def present_value(amount, year, rate):
    return amount / (1 + rate) ** (year - BASE_YEAR)


def year_reached(distance_ft, erosion_rate, start_year):
    return round(start_year + distance_ft / erosion_rate)


def run_scenario(props, s):
    rate = s.get('discount_rate', 0.03)
    years = list(range(BASE_YEAR, END_YEAR + 1))
    costs = pd.DataFrame(0.0, index=years, columns=OPTIONS)

    def add(option, year, amount):
        if BASE_YEAR <= year <= END_YEAR:
            costs.loc[year, option] += amount

    # Properties: lost when erosion arrives (waiting) or bought out early (retreat)
    loss_years = []
    for _, p in props.iterrows():
        lost = year_lost(p, s)
        loss_years.append(lost)
        sqft = p.get('Square feet')
        if pd.isna(sqft):
            sqft = s['default_sqft']
        demolition = sqft * s['demo_per_sqft']
        add('Do nothing', lost, p['Value ($)'] + demolition)
        add('Managed retreat', max(lost - s['retreat_lead_years'], BASE_YEAR),
            p['Value ($)'] * (1 + s['buyout_premium']) + demolition)

    # Street and pipes (uses the area rate)
    area_rate = s['erosion_rate'] * s.get('erosion_factor', 1.0)
    street_distance, street_start = street_distance_and_start(s)
    street_year = year_reached(street_distance, area_rate, street_start)
    street_cost = s['infra_cost_per_ft'] * s['length_ft']
    loss_years.append(street_year)
    add('Do nothing', street_year, street_cost)
    add('Managed retreat', max(street_year - s['retreat_lead_years'], BASE_YEAR), street_cost)
    add('Managed retreat', BASE_YEAR, s['demo_armor_per_ft'] * s['length_ft'])

    # Storm repairs: while waiting, the old wall is patched until it fails
    yearly_repair = s['repair_per_storm'] / s['years_between_storms']
    for y in range(BASE_YEAR, s['erosion_starts']):
        add('Do nothing', y, yearly_repair * (1 + s['repair_growth']) ** (y - BASE_YEAR))

    # Armor: build now, rebuild on a cycle, and lose the beach in front of it
    beach_gone = round(2017 + s['beach_width_ft'] / s['beach_erosion_rate'])
    for option, cost_per_ft in [('Rock revetment', s['revetment_per_ft']),
                                ('Concrete seawall', s['seawall_per_ft'])]:
        for y in range(BASE_YEAR, END_YEAR + 1, s['rebuild_every']):
            add(option, y, cost_per_ft * s['length_ft'])
        for y in range(beach_gone, END_YEAR + 1):
            add(option, y, s['beach_visits'] * s['value_per_visit'])

    discount = [present_value(1, y, rate) for y in years]
    cumulative = costs.mul(discount, axis=0).cumsum()
    totals = cumulative.iloc[-1].sort_values()

    # Recommendation: waiting is the baseline; best action is armor or retreat
    waiting = totals['Do nothing']
    actions = totals.drop('Do nothing')
    best = actions.index[0]
    first_loss = min(loss_years)
    plan_by = max(first_loss - s['retreat_lead_years'], BASE_YEAR)

    act_cheaper = cumulative['Do nothing'] > cumulative[best]
    tipping = None
    if act_cheaper.iloc[-1]:
        tipping = BASE_YEAR
        for y in reversed(years):
            if not act_cheaper[y]:
                tipping = y + 1
                break
        plan_by = min(plan_by, tipping)

    if tipping:
        headline = f"{best}"
        detail = (f"Cheaper than waiting from {tipping} on, saving ${waiting - actions[best]:,.0f} "
                  f"in today's dollars. Start planning by {plan_by}.")
    else:
        headline = "Wait and monitor"
        detail = (f"Waiting is {actions[best] / waiting - 1:.0%} cheaper than {best.lower()} for now. "
                  f"Prepare {best.lower()} as the fallback and start planning by {plan_by}.")

    return {
        'cumulative': cumulative, 'totals': totals, 'best_action': best,
        'tipping': tipping, 'plan_by': plan_by, 'first_loss': first_loss,
        'act_now': tipping is not None, 'headline': headline, 'detail': detail,
        'savings': waiting - actions[best],
    }


def at_risk_by_decade(props, s):
    t = props[['Name', 'Value ($)', 'Distance (ft)']].copy()
    t['Erosion rate (ft/yr)'] = [erosion_rate_at(p, s) for _, p in props.iterrows()]
    t['Year lost'] = [year_lost(p, s) for _, p in props.iterrows()]
    area_rate = s['erosion_rate'] * s.get('erosion_factor', 1.0)
    street_distance, street_start = street_distance_and_start(s)
    street = pd.DataFrame([{
        'Name': 'Street + sewer + water lines',
        'Value ($)': s['infra_cost_per_ft'] * s['length_ft'],
        'Distance (ft)': street_distance,
        'Erosion rate (ft/yr)': area_rate,
        'Year lost': year_reached(street_distance, area_rate, street_start)}])
    t = pd.concat([t, street], ignore_index=True)
    t = t[t['Year lost'] <= END_YEAR].sort_values('Year lost')
    t['Decade'] = (t['Year lost'] // 10 * 10).astype(int).astype(str) + 's'
    return t


def sensitivity(props, base):
    factor = base.get('erosion_factor', 1.0)
    tests = {
        'Base case': {},
        'Low sea-level rise': scenario('Low'),
        'High sea-level rise': scenario('High'),
        # relative to whatever erosion speed is set now (1.0 unless a slider changed it)
        'Erosion 20% slower': {'erosion_factor': factor * 0.8},
        'Erosion 40% slower': {'erosion_factor': factor * 0.6},
        'Erosion 2x faster': {'erosion_factor': factor * 2.0},   # backtest: 1998-2016 ran ~2x the old rate
        'Beach worth $10/visit': {'value_per_visit': 10},
        'Beach not counted ($0)': {'value_per_visit': 0},
        'All costs 50% lower': scale_costs(base, 0.5),
        'All costs 2x higher': scale_costs(base, 2.0),
        'Buyout premium 30%': {'buyout_premium': 0.30},
    }
    if base['repair_per_storm'] > 0:
        tests['Old wall fails 2030'] = {'erosion_starts': 2030}
        tests['Old wall fails 2050'] = {'erosion_starts': 2050}

    rows, base_winner = [], None
    for label, changes in tests.items():
        totals = run_scenario(props, {**base, **changes})['totals']
        winner, runner_up = totals.index[0], totals.index[1]
        base_winner = base_winner or winner
        rows.append({
            'Test': label, 'Cheapest': winner, 'Cost ($)': round(totals.iloc[0]),
            'Runner-up': runner_up, 'Gap': f"{totals.iloc[1] / totals.iloc[0] - 1:.0%}",
            'Answer flips?': 'YES' if winner != base_winner else '',
        })
    return pd.DataFrame(rows)
