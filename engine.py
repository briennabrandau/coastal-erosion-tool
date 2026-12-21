"""Cost engine: compares waiting, armoring, adding sand and managed retreat for one stretch of coast.

Main pieces, in the order they're used:
  load_area        read an area spreadsheet
  yearly_costs     what each option costs in each year (before converting to today's dollars)
  run_scenario     totals, the recommendation, and when to start planning
  best_pathway     the best phased plan: add sand for a while, then switch to something else
  who_is_affected  households, beach access and tax base for each option
  sensitivity      reruns everything with one assumption changed at a time
"""
import numpy as np
import pandas as pd

BASE_YEAR = 2026
END_YEAR = 2100
YEARS = list(range(BASE_YEAR, END_YEAR + 1))
OPTIONS = ['Do nothing', 'Managed retreat', 'Rock revetment', 'Concrete seawall', 'Beach nourishment']
SWITCH_TO = ['Do nothing', 'Managed retreat', 'Rock revetment', 'Concrete seawall']  # after a sand phase
WHOLE_NUMBER_SETTINGS = ['erosion_starts', 'rebuild_every', 'retreat_lead_years', 'nourish_every']
MIN_RATE = 0.01       # ft/yr: slowest erosion the tool works with (a rate of 0 would mean dividing by zero)
NEVER = 9999          # 'year lost' for a home that can't be placed (no distance measured): never counted

# Settings older spreadsheets may not have
DEFAULTS = {
    'nourish_per_ft': 4273,   # $ per foot of beach per refill: Broad Beach's ~$31M project / 7,255 ft (estimate)
    'nourish_every': 7,       # years between refills at today's erosion speed (assumption)
    'discount_rate': 0.03,
    'erosion_factor': 1.0,
    # A building on a bluff is condemned before the edge actually reaches it: Santa Barbara County
    # red-tags at 5 ft, and Pacifica condemned 310 Esplanade at ~38 ft. Counting it lost when the
    # edge is this close keeps loss dates from running late (see tools/backtest_sites.py).
    'cliff_setback_ft': 10,
}

# Sea-level scenarios scale each area's measured erosion rate (assumptions)
SCENARIO_FACTORS = {
    'Low': (1.0, 0.03),    # erosion stays at the measured rates; repairs grow 3%/yr
    'High': (1.5, 0.07),   # erosion 1.5x faster; repairs grow 7%/yr
}
RATE_COLUMN = 'Erosion rate (ft/yr)'          # optional per-home rate in the Properties sheet
CLIFF_COLUMN = 'Distance to cliff edge (ft)'  # optional; better than shoreline distance on bluffs
UNITS_COLUMN = 'Housing units'                # optional; 1 if blank (apartment buildings have more)
COST_KEYS = ['revetment_per_ft', 'seawall_per_ft', 'infra_cost_per_ft', 'repair_per_storm', 'nourish_per_ft']
PROPERTY_TAX_RATE = 0.01   # California's base rate (Prop 13) is 1% of assessed value, for all local governments
CITY_SHARE_OF_BASE_TAX = 0.20   # cities' average share of that 1% statewide (Legislative Analyst's Office, 2016)


def load_area(file):
    """Read an area spreadsheet (path or uploaded file) -> (name, properties, settings)."""
    table = pd.read_excel(file, sheet_name='Settings')
    s = dict(zip(table['Setting'], table['Value']))
    s = with_defaults(s)
    props = pd.read_excel(file, sheet_name='Properties').dropna(subset=['Value ($)'])
    for column in ['Square feet', RATE_COLUMN, CLIFF_COLUMN, UNITS_COLUMN, 'Lat', 'Lon']:
        if column not in props:
            props[column] = None
    return s['area_name'], props.reset_index(drop=True), s


def with_defaults(s):
    """Fill in any missing newer settings and make whole-number settings whole numbers."""
    s = {**DEFAULTS, **{k: v for k, v in s.items() if not (isinstance(v, float) and pd.isna(v))}}
    for key in WHOLE_NUMBER_SETTINGS:
        if key in s:
            s[key] = int(s[key])
    # rates the math divides by: never missing, zero or negative
    s['erosion_rate'] = max(float(s.get('erosion_rate', 1.0)), MIN_RATE)
    s['beach_erosion_rate'] = max(float(s.get('beach_erosion_rate', s['erosion_rate'])), MIN_RATE)
    for key in ('rebuild_every', 'nourish_every', 'years_between_storms'):
        if key in s:
            s[key] = max(int(s[key]), 1)
    return s


def scenario(name):
    factor, growth = SCENARIO_FACTORS[name]
    return {'erosion_factor': factor, 'repair_growth': growth}


# ---------- When does erosion reach things? ----------
def erosion_rate_at(home, s):
    """A home's own measured rate if it has one, otherwise the area's rate.

    Rates of zero or less (shoreline held by armor, or growing) fall back to the
    area rate, which for armored areas is the "if the wall fails" rate."""
    rate = home.get(RATE_COLUMN)
    if rate is None or pd.isna(rate) or rate <= 0:
        rate = s['erosion_rate']
    return max(rate, MIN_RATE) * s.get('erosion_factor', 1.0)


def area_rate(s):
    return s['erosion_rate'] * s.get('erosion_factor', 1.0)


def distance_and_start(home, s):
    """How far erosion has to travel to reach a home, and the year it starts travelling.

    On a bluff, a building is condemned when the cliff edge reaches it, long before the
    waterline does (at 310 Esplanade the waterline was still ~220 ft away in 2016). So if a
    cliff-edge distance is given, use it. It's measured on today's imagery, so erosion
    counts from today (or from when the old wall fails, if that's later).
    Otherwise use the distance to the USGS 2016 shoreline, counted from erosion_starts."""
    cliff = home.get(CLIFF_COLUMN)
    if pd.notna(cliff):   # lost once the edge is within the setback, not when it touches the wall
        return max(cliff - s.get('cliff_setback_ft', 0), 0), max(s['erosion_starts'], BASE_YEAR)
    return home['Distance (ft)'], s['erosion_starts']


def street_distance_and_start(s):
    """Same idea as distance_and_start, for the street and the pipes under it."""
    cliff = s.get('street_cliff_distance_ft')
    if cliff is not None and pd.notna(cliff):
        return cliff, max(s['erosion_starts'], BASE_YEAR)
    return s['street_distance_ft'], s['erosion_starts']


def year_reached(distance_ft, erosion_rate, start_year):
    if pd.isna(distance_ft):
        return NEVER
    return round(start_year + max(distance_ft, 0) / max(erosion_rate, MIN_RATE))


def year_lost(home, s):
    """The year erosion reaches a home. If the measured rate says it already got there before today
    (the home still stands, usually because something is holding the coast back), it's at risk now:
    counted as this year, not a past year that the costs would skip."""
    distance, start = distance_and_start(home, s)
    return max(year_reached(distance, erosion_rate_at(home, s), start), BASE_YEAR)


def home_value(home):
    """A home's value, 0 if it's blank (so one missing value can't turn every total into nothing)."""
    value = home.get('Value ($)')
    return 0.0 if value is None or pd.isna(value) else float(value)


def already_reached(props, s):
    """How many homes the measured erosion should already have reached before today (they still stand,
    usually behind a wall or rocks, or the shoreline has been built out with sand)."""
    s = with_defaults(s)
    count = 0
    for _, home in props.iterrows():
        distance, start = distance_and_start(home, s)
        if year_reached(distance, erosion_rate_at(home, s), start) < BASE_YEAR:
            count += 1
    return count


def street_year_lost(s):
    distance, start = street_distance_and_start(s)
    return max(year_reached(distance, area_rate(s), start), BASE_YEAR)


def units(home):
    n = home.get(UNITS_COLUMN)
    return 1 if pd.isna(n) else n


# ---------- Money ----------
def scale_costs(s, factor):
    return {k: s.get(k, DEFAULTS.get(k, 0)) * factor for k in COST_KEYS}


def present_value(amount, year, rate):
    return amount / (1 + rate) ** (year - BASE_YEAR)


def discount_factors(s):
    return pd.Series([present_value(1, y, s['discount_rate']) for y in YEARS], index=YEARS)


def refill_every(s):
    """Years between sand refills. Faster erosion washes sand away sooner."""
    return max(2, round(s['nourish_every'] / s.get('erosion_factor', 1.0)))


def sand_costs(s, until=END_YEAR + 1):
    """Cost of refilling the beach with sand from today until `until` (not included)."""
    costs = pd.Series(0.0, index=YEARS)
    for y in range(BASE_YEAR, min(until, END_YEAR + 1), refill_every(s)):
        costs[y] += s['nourish_per_ft'] * s['length_ft']
    return costs


def yearly_costs(props, s, start=BASE_YEAR):
    """What each option costs in each year, before converting to today's dollars.

    start: the year the option begins. Before that, sand holds the shoreline in place, so
    erosion is paused and everything is pushed back by (start - today) years. With
    start=BASE_YEAR this is the plain comparison of options starting now."""
    s = with_defaults(s)
    delay = start - BASE_YEAR
    costs = pd.DataFrame(0.0, index=YEARS, columns=SWITCH_TO)

    def add(option, year, amount):
        if BASE_YEAR <= year <= END_YEAR:
            costs.loc[year, option] += amount

    # Homes: lost when erosion arrives (waiting) or bought out early (retreat). Done for all homes
    # at once (big stretches of coast have hundreds of homes, and this runs for every what-if test).
    if len(props):
        lost = np.array([year_lost(p, s) for _, p in props.iterrows()]) + delay
        sqft = pd.to_numeric(props['Square feet'], errors='coerce').fillna(s['default_sqft']).to_numpy() \
            if 'Square feet' in props else np.full(len(props), s['default_sqft'])
        values = pd.to_numeric(props['Value ($)'], errors='coerce').fillna(0).to_numpy()
        demolition = sqft * s['demo_per_sqft']
        bought = np.maximum(lost - s['retreat_lead_years'], start)
        for option, years, amounts in [('Do nothing', lost, values + demolition),
                                       ('Managed retreat', bought, values * (1 + s['buyout_premium']) + demolition)]:
            inside = (years >= BASE_YEAR) & (years <= END_YEAR)
            column = np.zeros(len(YEARS))
            np.add.at(column, (years[inside] - BASE_YEAR).astype(int), amounts[inside])
            costs[option] += column

    # Street and pipes (use the area's rate)
    street_year = street_year_lost(s) + delay
    street_cost = s['infra_cost_per_ft'] * s['length_ft']
    add('Do nothing', street_year, street_cost)
    add('Managed retreat', max(street_year - s['retreat_lead_years'], start), street_cost)
    add('Managed retreat', start, s['demo_armor_per_ft'] * s['length_ft'])

    # Storm repairs: while waiting, an old wall is patched until it fails
    yearly_repair = s['repair_per_storm'] / s['years_between_storms']
    for y in range(start, s['erosion_starts'] + delay):
        add('Do nothing', y, yearly_repair * (1 + s['repair_growth']) ** (y - BASE_YEAR))

    # Armor: build, rebuild on a cycle, and lose the beach in front of it
    beach_gone = round(2017 + s['beach_width_ft'] / s['beach_erosion_rate']) + delay
    for option, cost_per_ft in [('Rock revetment', s['revetment_per_ft']),
                                ('Concrete seawall', s['seawall_per_ft'])]:
        for y in range(start, END_YEAR + 1, s['rebuild_every']):
            add(option, y, cost_per_ft * s['length_ft'])
        for y in range(max(beach_gone, start), END_YEAR + 1):
            add(option, y, s['beach_visits'] * s['value_per_visit'])
    return costs


# ---------- Comparison and recommendation ----------
def run_scenario(props, s):
    s = with_defaults(s)
    costs = yearly_costs(props, s)
    costs['Beach nourishment'] = sand_costs(s)   # keep adding sand through 2100
    cumulative = costs.mul(discount_factors(s), axis=0).cumsum()
    totals = cumulative.iloc[-1].sort_values()

    # Recommendation: waiting is the baseline; the best action is whichever other option is cheapest
    waiting = totals['Do nothing']
    actions = totals.drop('Do nothing')
    best = actions.index[0]
    loss_years = [year_lost(p, s) for _, p in props.iterrows()] + [street_year_lost(s)]
    first_loss = min(loss_years)
    plan_by = max(first_loss - s['retreat_lead_years'], BASE_YEAR)   # may be after 2100: nothing reached by then

    act_cheaper = cumulative['Do nothing'] > cumulative[best]
    tipping = None
    if act_cheaper.iloc[-1]:
        tipping = BASE_YEAR
        for y in reversed(YEARS):
            if not act_cheaper[y]:
                tipping = y + 1
                break
        plan_by = min(plan_by, tipping)

    if tipping:
        headline = f"{best}"
        detail = (f"Cheaper than waiting from {tipping} on, saving ${waiting - actions[best]:,.0f} "
                  f"in today's dollars. Start planning by {plan_by}.")
    elif first_loss > END_YEAR:
        headline = "Wait and monitor"
        detail = (f"Erosion doesn't reach any home or the street before 2100 at these rates, so waiting costs "
                  f"the least. Check again every few years, and plan {best.lower()} if erosion speeds up.")
    elif waiting <= 0:
        headline = "Wait and monitor"
        detail = (f"Waiting costs almost nothing here through 2100. Prepare {best.lower()} as the fallback "
                  f"and start planning by {plan_by}.")
    else:
        headline = "Wait and monitor"
        extra = actions[best] / waiting - 1
        detail = (f"Waiting costs less for now: {best.lower()} would cost {extra:.0%} more. "
                  f"Prepare {best.lower()} as the fallback and start planning by {plan_by}.")

    return {
        'cumulative': cumulative, 'totals': totals, 'best_action': best,
        'tipping': tipping, 'plan_by': plan_by, 'first_loss': first_loss,
        'act_now': tipping is not None, 'headline': headline, 'detail': detail,
        'savings': waiting - actions[best],
    }


def best_pathway(props, s, step=5):
    """The cheapest phased plan: add sand until a switch year, then wait, retreat or armor.

    Tries every switch year (every `step` years) and every follow-up option, and returns
    the cheapest, with its yearly costs, so it can be compared with picking one option now."""
    s = with_defaults(s)
    discount = discount_factors(s)
    best = None
    for switch in range(BASE_YEAR + step, END_YEAR, step):
        sand = sand_costs(s, until=switch)
        later = yearly_costs(props, s, start=switch)
        for option in SWITCH_TO:
            series = sand + later[option]
            total = (series * discount).sum()
            if best is None or total < best['total']:
                best = {'switch_year': switch, 'then': option, 'total': total, 'yearly': series}
    best['refills'] = len(range(BASE_YEAR, best['switch_year'], refill_every(s)))
    best['refill_cost'] = s['nourish_per_ft'] * s['length_ft']
    best['every'] = refill_every(s)
    return best


def triggers(props, s, result):
    """Plain-language warning signs that should set each step of the plan in motion."""
    s = with_defaults(s)
    lead_ft = round(area_rate(s) * s['retreat_lead_years'])
    return {
        'plan_by': result['plan_by'],
        'act_by': result['tipping'],
        'first_loss': result['first_loss'],
        'distance_trigger_ft': lead_ft,
        'rate_ft_per_year': round(area_rate(s), 1),
    }


# ---------- Who's affected ----------
def who_is_affected(props, s):
    """For each option: households displaced, beach access, and property tax base lost by 2100."""
    s = with_defaults(s)
    lost = [(year_lost(p, s), units(p), home_value(p), units(p) > 1)
            for _, p in props.iterrows()]
    by_2100 = [x for x in lost if x[0] <= END_YEAR]
    households = sum(x[1] for x in by_2100)
    in_apartments = sum(x[1] for x in by_2100 if x[3])
    first = min((x[0] for x in by_2100), default=None)
    tax = sum(x[2] for x in by_2100) * PROPERTY_TAX_RATE
    beach_gone = round(2017 + s['beach_width_ft'] / s['beach_erosion_rate'])
    beach_gone = max(beach_gone, BASE_YEAR)
    street = street_year_lost(s)
    visits = s['beach_visits']

    def row(option, displaced, when, beach, tax_lost, street_note):
        return {'Option': option, 'Households displaced by 2100': displaced, 'When': when,
                'Public beach': beach, 'Property tax base lost ($/yr)': tax_lost, 'Street': street_note}

    lead = s['retreat_lead_years']
    street_text = f"lost {street}" if street <= END_YEAR else 'safe to 2100'
    return pd.DataFrame([
        row('Do nothing', households, f"from {first}" if first else '-', 'kept (moves inland)', tax, street_text),
        row('Managed retreat', households, f"from {max(first - lead, BASE_YEAR)}" if first else '-',
            'kept (moves inland)', tax, f"moved {max(street - lead, BASE_YEAR)}" if street <= END_YEAR else 'safe to 2100'),
        row('Rock revetment', 0, '-', f"gone by {beach_gone} ({visits:,.0f} visits/yr)", 0, 'protected'),
        row('Concrete seawall', 0, '-', f"gone by {beach_gone} ({visits:,.0f} visits/yr)", 0, 'protected'),
        row('Beach nourishment', 0, '-', 'kept while sand is added', 0, 'protected while sand is added'),
    ]), {'households': households, 'in_apartments': in_apartments, 'tax': tax, 'beach_gone': beach_gone}


# ---------- Losses and what-ifs ----------
def at_risk_by_decade(props, s):
    s = with_defaults(s)
    t = props[['Name', 'Value ($)', 'Distance (ft)']].copy()
    t['Erosion rate (ft/yr)'] = [erosion_rate_at(p, s) for _, p in props.iterrows()]
    t['Year lost'] = [year_lost(p, s) for _, p in props.iterrows()]
    street_distance, _ = street_distance_and_start(s)
    street = pd.DataFrame([{
        'Name': 'Street + sewer + water lines',
        'Value ($)': s['infra_cost_per_ft'] * s['length_ft'],
        'Distance (ft)': street_distance,
        'Erosion rate (ft/yr)': area_rate(s),
        'Year lost': street_year_lost(s)}])
    t = pd.concat([t, street], ignore_index=True)
    t = t[t['Year lost'] <= END_YEAR].sort_values('Year lost')
    t['Decade'] = (t['Year lost'] // 10 * 10).astype(int).astype(str) + 's'
    return t


def sensitivity(props, base):
    base = with_defaults(base)
    factor = base['erosion_factor']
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
    if base['repair_per_storm'] > 0 or base['erosion_starts'] > BASE_YEAR:   # an existing wall holds for now
        tests['Old wall fails 2030'] = {'erosion_starts': 2030}
        tests['Old wall fails 2050'] = {'erosion_starts': 2050}

    action = run_scenario(props, base)['best_action']   # the recommended action with today's settings
    rows, base_winner = [], None
    for label, changes in tests.items():
        totals = run_scenario(props, {**base, **changes})['totals']
        winner, runner_up = totals.index[0], totals.index[1]
        base_winner = base_winner or winner
        rows.append({
            'Test': label, 'Cheapest': winner, 'Cost ($)': round(totals.iloc[0]),
            'Runner-up': runner_up,
            'Gap': f"{totals.iloc[1] / totals.iloc[0] - 1:.0%}" if totals.iloc[0] > 0 else 'next costs more',
            'Answer flips?': 'YES' if winner != base_winner else '',
            # how much the recommended action saves vs. waiting under this test (negative = waiting cheaper)
            'Saving vs waiting ($)': round(totals['Do nothing'] - totals[action]),
        })
    return pd.DataFrame(rows)


def saving_range(sens):
    """Lowest and highest saving of the recommended action across the what-if tests."""
    return sens['Saving vs waiting ($)'].min(), sens['Saving vs waiting ($)'].max()
