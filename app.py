"""Web app. Two pages:
  home - full-screen beach, title and "Get started"; scroll down for what the tool does and why
  tool - pick an area, move the sliders, see the answer. A Malibu demo is offered on arrival.

Run it with:  streamlit run app.py
"""
import base64
import io
import os

import pandas as pd
import streamlit as st

import engine
import report

HERE = os.path.dirname(os.path.abspath(__file__))
AREAS = os.path.join(HERE, 'areas')
SHORELINES = os.path.join(HERE, 'shorelines')
EXAMPLES = {
    'Broad Beach, Malibu': 'Broad_Beach_inputs.xlsx',
    'Esplanade, Pacifica': 'Esplanade_inputs.xlsx',
    'Beach Blvd, Pacifica': 'Beach_Blvd_inputs.xlsx',
}
DEMO_AREA = 'Broad Beach, Malibu'
OWN = 'Your own area'

# Sliders: (setting, label, min, max, step, shown as)
# "shown as" converts between the setting and the slider: '%' shows 0.15 as 15.
SLIDERS = [
    ('erosion_factor', 'Erosion speed (x the measured rate)', 0.5, 2.5, 0.1, 'x'),
    ('revetment_per_ft', 'Rock revetment cost ($ per foot)', 2000, 20000, 250, '$'),
    ('seawall_per_ft', 'Concrete seawall cost ($ per foot)', 5000, 40000, 500, '$'),
    ('nourish_per_ft', 'Adding sand: cost per foot of beach, each time ($)', 1000, 15000, 250, '$'),
    ('nourish_every', 'Sand added every (years)', 2, 20, 1, 'yrs'),
    ('value_per_visit', 'Value of one beach visit ($)', 0, 100, 1, '$'),
    ('buyout_premium', 'Buyout premium on top of home value (%)', 0, 50, 1, '%'),
    ('retreat_lead_years', 'Buy homes out this many years early', 0, 30, 1, 'yrs'),
    ('rebuild_every', 'Walls rebuilt every (years)', 10, 50, 5, 'yrs'),
    ('discount_rate', 'Discount rate (%)', 0.0, 7.0, 0.5, '%'),
]
ADVANCED = [
    ('infra_cost_per_ft', 'Street + pipes replacement ($ per foot)', 0, 5000, 50, '$'),
    ('demo_per_sqft', 'Demolition ($ per sq ft)', 0, 60, 1, '$'),
    ('repair_growth', 'Yearly growth in storm repairs (%)', 0, 15, 1, '%'),
]

st.set_page_config(page_title='Coastal Erosion Decision Tool', page_icon='🌊',
                   layout='wide', initial_sidebar_state='collapsed')


# ---------- Small helpers ----------
def html(text):
    st.markdown(text, unsafe_allow_html=True)


def money(amount):
    """36,029,989 -> '$36M', 1,567,657 -> '$1.6M', 313,531 -> '$314K'."""
    if abs(amount) >= 1e7:
        return f"${amount / 1e6:,.0f}M"
    if abs(amount) >= 1e6:
        return f"${amount / 1e6:,.1f}M"
    if abs(amount) >= 1e3:
        return f"${amount / 1e3:,.0f}K"
    return f"${amount:,.0f}"


def go(page):
    st.session_state.page = page


def load_style():
    """Page styles, with the beach picture embedded (a photo at assets/beach.jpg wins over the drawing)."""
    photo, drawing = os.path.join(HERE, 'assets', 'beach.jpg'), os.path.join(HERE, 'assets', 'beach.svg')
    path, mime = (photo, 'image/jpeg') if os.path.exists(photo) else (drawing, 'image/svg+xml')
    with open(path, 'rb') as f:
        beach = f"data:{mime};base64,{base64.b64encode(f.read()).decode()}"
    fonts = ''
    for family, weight, file in [('Sora', 300, 'sora-latin-300'), ('Sora', 600, 'sora-latin-600'),
                                 ('Sora', 700, 'sora-latin-700'), ('Inter', 400, 'inter-latin-400'),
                                 ('Inter', 500, 'inter-latin-500'), ('Inter', 600, 'inter-latin-600')]:
        with open(os.path.join(HERE, 'assets', 'fonts', f'{file}-normal.woff2'), 'rb') as f:
            data = base64.b64encode(f.read()).decode()
        fonts += (f"@font-face {{ font-family: '{family}'; font-weight: {weight}; font-display: swap; "
                  f"src: url(data:font/woff2;base64,{data}) format('woff2'); }}\n")
    with open(os.path.join(HERE, 'style.css')) as f:
        html(f"<style>{fonts}:root {{ --beach: url('{beach}'); }}\n{f.read()}</style>")


@st.cache_resource(show_spinner='Loading USGS shorelines (first time only)...')
def shorelines():
    import geo   # only needed for measuring, so loaded only when used
    return geo.load_shorelines(SHORELINES)


def template_settings():
    """Default settings from the blank template (blank ones come back as NaN)."""
    table = pd.read_excel(os.path.join(AREAS, 'BLANK_Area_Template.xlsx'), sheet_name='Settings')
    return dict(zip(table['Setting'], table['Value']))


# ---------- Home page ----------
def home():
    html('<div class="page-home"></div>')
    with st.container(key='hero'):
        html("""<div class="eyebrow">California coast · 2026 to 2100</div>
        <h1>Coastal Erosion<br>Decision Tool</h1>
        <p class="tagline">Build a wall, move back, or wait?</p>
        <p class="lead">A free tool that prices every option for a stretch of eroding coast,
        and tells you which is cheapest and when to start.</p>""")
        st.button('Get started →', type='primary', on_click=go, args=('tool',))
        html('<div class="scroll-hint">Scroll to learn more ↓</div>')

    with st.container(key='below'):
        html("""<div class="eyebrow">What the tool does</div>
        <h2>It compares four choices, year by year, through 2100</h2>
        <p class="lead">When erosion is heading toward homes and streets, a town can wait, build a rock
        revetment, build a concrete seawall, or buy homes out and move back. The tool adds up what each one
        would cost every year until 2100, in today's dollars, and shows which is cheapest.</p>""")
        steps = [
            ('Measure', 'Each home is measured against USGS shoreline surveys from 1998 and 2016: how far it is '
             'from the coast (or the cliff edge), and how fast the coast is moving there.'),
            ('Price', 'Homes and streets lost, walls built and rebuilt every 20 years, beach lost in front of '
             'walls, and buyouts for retreat, all added up year by year.'),
            ('Decide', 'The cheapest option, the year it starts paying off, the year to start planning, and '
             'which assumptions would change the answer. Every number is a slider you can move.'),
        ]
        for col, (title, text) in zip(st.columns(3), steps):
            with col.container(key=f'card-{title}'):
                html(f'<h3>{title}</h3><p class="small">{text}</p>')

        html("""<div class="section"><div class="eyebrow">Why it exists</div>
        <h2>Coastal towns have to make a very expensive call, often too late</h2>
        <p class="lead">Much of California's coast is eroding, and the choices are costly and hard to undo.
        A wall can cost tens of millions and slowly take the beach with it; retreat means buying people's homes.
        These decisions usually wait for a consultant's study or the next big storm. This tool gives anyone,
        from a resident to a city council, a clear first answer from public data in minutes, and shows
        exactly which assumptions it depends on.</p>
        <p class="small">It was tested on two Pacifica neighborhoods, where it reached the same answers as the
        city's own 2018 study, and on Malibu's Broad Beach, where homeowners did build a rock revetment.</p></div>""")
        st.button('Get started →', type='primary', on_click=go, args=('tool',), key='start-2')
        html("""<div class="footer">Data: USGS California shorelines 1998–2016 · City of Pacifica sea-level rise
        studies (2018) · California Coastal Commission beach valuation (2015). A student capstone project:
        estimates, not engineering advice.</div>""")


# ---------- Demo ----------
@st.dialog('Welcome to the tool')
def demo_offer():
    st.write('Want a 30-second walkthrough? The demo uses **Broad Beach in Malibu**: 48 beachfront homes '
             'where the tool decides between waiting, a wall, and moving back.')
    left, right = st.columns(2)
    if left.button('▶ Watch the demo', type='primary', width='stretch'):
        start_demo()
        st.rerun()
    if right.button("Skip, I'll explore", width='stretch'):
        st.rerun()


def start_demo():
    st.session_state.demo_step = 1
    st.session_state.area = DEMO_AREA
    reset_sliders()   # start the demo from the default numbers


def demo_steps(name, props, result, flips, tests):
    total = props['Value ($)'].sum()
    return [
        ('This is Broad Beach in Malibu',
         f"{len(props)} beachfront homes worth about {money(total)} in total. The tool has measured each one "
         "against USGS shoreline surveys: how far it is from the shore and how fast the coast is moving there."),
        (f"The answer: {result['headline'].lower()}",
         f"{result['detail']} The dark panel always shows the current answer."),
        ('Every assumption is a slider',
         "Costs, erosion speed, beach value and more are on the left. Move one and the whole answer updates. "
         "We just set erosion to 0.6x (40% slower than measured). Look at what it does to the answer."),
        ('How sure is it?',
         f"The tool reruns everything {tests} more times, changing one assumption each time, and gets the same "
         f"answer in {tests - flips} of them. The dropdown under the answer shows which ones flip it. "
         "Now it's yours: pick an area at the top, or build your own."),
    ]


def demo_banner(steps):
    step = st.session_state.demo_step
    title, text = steps[step - 1]
    with st.container(key='demo'):
        html(f'<div class="eyebrow">Demo · step {step} of {len(steps)}</div><h3>{title}</h3><p>{text}</p>')
        left, right, _ = st.columns([1, 1.4, 3])
        if step < len(steps):
            left.button('Next →', type='primary', key='demo-next', on_click=next_demo_step)
        else:
            left.button('Finish', type='primary', key='demo-done', on_click=end_demo)
        right.button('✕ Exit demo', key='demo-exit', on_click=end_demo)
    # Glow around the part of the page this step talks about
    target = {2: 'result', 3: 'sliders', 4: 'details'}.get(step)
    if target:
        html(f'<style>.st-key-{target} {{ box-shadow: 0 0 0 2px #5cc8ff, 0 0 40px rgba(92,200,255,.35); }}</style>')


def next_demo_step():
    st.session_state.demo_step += 1
    if st.session_state.demo_step == 3:   # show what one slider does
        st.session_state[f'slider-erosion_factor-{DEMO_AREA}'] = 0.6


def end_demo():
    st.session_state.demo_step = 0
    reset_sliders()


# ---------- Sliders ----------
# Each slider's value lives in st.session_state under 'slider-<setting>-<area>', and its starting
# value under st.session_state.slider_defaults. Resetting copies the defaults back, which also
# moves the slider on screen.
def reset_sliders():
    for key, default in st.session_state.get('slider_defaults', {}).items():
        st.session_state[key] = default


def slider(setting, label, low, high, step, unit, s, area):
    value = s.get(setting, 1.0 if setting == 'erosion_factor' else 0.03 if setting == 'discount_rate' else low)
    shown = value * 100 if unit == '%' else value
    is_int = isinstance(step, int) and unit != 'x'
    shown = int(min(max(shown, low), high)) if is_int else float(min(max(shown, low), high))
    key = f'slider-{setting}-{area}'
    st.session_state.setdefault('slider_defaults', {})[key] = shown
    if key not in st.session_state:
        st.session_state[key] = shown
    fmt = {'$': '$%d', '%': '%.1f%%' if not is_int else '%d%%', 'x': '%.1fx', 'yrs': '%d yrs'}[unit]
    picked = st.slider(label, low, high, step=step, format=fmt, key=key)
    return picked / 100 if unit == '%' else picked


def assumption_panel(s, area):
    """Sliders for the main assumptions. Returns the settings with the slider values applied."""
    s = dict(s)
    with st.container(key='sliders'):
        html('<h3>Assumptions</h3><p class="small">Start from local numbers; move any slider to test it.</p>')
        for setting, label, low, high, step, unit in SLIDERS:
            s[setting] = slider(setting, label, low, high, step, unit, s, area)
        with st.expander('More settings'):
            for setting, label, low, high, step, unit in ADVANCED:
                s[setting] = slider(setting, label, low, high, step, unit, s, area)
        st.button('Reset to defaults', width='stretch', on_click=reset_sliders)
    for key in engine.WHOLE_NUMBER_SETTINGS:
        s[key] = int(s[key])
    return s


# ---------- Your own area (built on the page, no spreadsheet needed) ----------
def own_area():
    """Lets someone describe their own stretch of coast. Returns (name, props, settings) or None."""
    defaults = template_settings()
    if 'own_props' not in st.session_state:
        st.session_state.own_props = pd.DataFrame({
            'Name': pd.Series(dtype=str), 'Value ($)': pd.Series(dtype=float),
            engine.CLIFF_COLUMN: pd.Series(dtype=float), 'Distance (ft)': pd.Series(dtype=float),
            engine.RATE_COLUMN: pd.Series(dtype=float)})
    with st.container(key='own'):
        html('<h3>Describe your stretch of coast</h3><p class="small">List the homes, then click Measure to '
             'look up how far each is from the shore and how fast the coast is moving there.</p>')
        a, b = st.columns(2)
        name = a.text_input('Name of the area', value=st.session_state.get('own_name', ''),
                            placeholder='e.g. Ocean Ave, Carmel')
        city = b.text_input('City and state', placeholder='e.g. Carmel, CA')
        st.session_state.own_name = name
        table = st.data_editor(
            st.session_state.own_props, num_rows='dynamic', width='stretch', key='own-table',
            column_config={
                'Name': st.column_config.TextColumn('Street address', required=True),
                'Value ($)': st.column_config.NumberColumn('Value ($)', format='$%,.0f', min_value=0),
                engine.CLIFF_COLUMN: st.column_config.NumberColumn(
                    'Cliff edge (ft, optional)', help='On a bluff: building to cliff edge, measured in Google Maps'),
                'Distance (ft)': st.column_config.NumberColumn('To shoreline (ft)', disabled=True),
                engine.RATE_COLUMN: st.column_config.NumberColumn('Erosion (ft/yr)', format='%.2f', disabled=True),
            })
        c, d, e = st.columns(3)
        length = c.number_input('Length of coast (ft)', 0, 100_000, 1000, 100)
        street = d.number_input('Street to shoreline (ft)', 0, 5000, 200, 10)
        beach_width = e.number_input('Beach width today (ft)', 0, 2000, 100, 10)
        visits = c.number_input('Beach visits per year', 0, 10_000_000, 50_000, 1000)
        starts = d.number_input('Year erosion reaches assets', 2016, 2100, 2016,
                                help='2016 if it is already eroding; the year an old wall should fail if armored')
        if e.button('📍 Measure addresses', type='primary', disabled=not city or table.empty,
                    width='stretch'):
            import geo
            bar = st.progress(0.0)
            props = table.assign(**{'Square feet': None})
            props, _, not_found = geo.auto_measure(props, city, shorelines(),
                                                   progress=lambda f, text: bar.progress(f, text))
            bar.empty()
            st.session_state.own_props = props.drop(columns='Square feet')
            if not_found:
                st.warning("Couldn't find: " + ', '.join(not_found))
            st.rerun()

    st.session_state.own_props = table
    ready = table.dropna(subset=['Value ($)'])
    ready = ready[ready['Distance (ft)'].notna() | ready[engine.CLIFF_COLUMN].notna()]
    if not name or ready.empty:
        st.info('Add at least one home with a value, then click **Measure addresses** to see the answer.')
        return None
    rates = ready[engine.RATE_COLUMN][ready[engine.RATE_COLUMN] > 0]
    area_rate = float(rates.median()) if not rates.empty else 1.0
    s = {**defaults, 'city': city, 'area_name': name, 'erosion_rate': area_rate, 'erosion_starts': int(starts),
         'length_ft': length, 'street_distance_ft': street, 'beach_width_ft': beach_width,
         'beach_erosion_rate': area_rate, 'beach_visits': visits}
    props = ready.assign(**{'Square feet': None}).reset_index(drop=True)
    return name, props, s


def what_if_list(sens):
    """The sensitivity table as a short list: which tests keep the answer and which flip it."""
    rows = []
    for _, row in sens.iloc[1:].iterrows():   # row 0 is the base case
        if row['Answer flips?'] == 'YES':
            rows.append(f'<li class="flip"><b>✕ {row["Test"]}</b><span>answer becomes {"wait" if row["Cheapest"] == "Do nothing" else row["Cheapest"].lower()}</span></li>')
        else:
            rows.append(f'<li class="hold"><b>✓ {row["Test"]}</b><span>same answer</span></li>')
    return f'<ul class="whatifs">{"".join(rows)}</ul>'


# ---------- Tabs: plan, map, who's affected ----------
def plan_tab(props, s, result):
    """The recommended plan as a timeline, the warning sign to watch for, and the phased alternative."""
    t = engine.triggers(props, s, result)
    best = result['best_action']
    action_word = {'Managed retreat': 'start buyouts', 'Beach nourishment': 'start adding sand'}.get(best, 'build it')
    steps = [(engine.BASE_YEAR, 'Start monitoring',
              'Measure the beach width and the cliff edge or shoreline once a year, and after big storms.')]
    steps.append((t['plan_by'], f'Start planning {best.lower()}', 'Studies, permits and funding take years, '
                  'especially for walls in California.'))
    if t['act_by']:
        steps.append((t['act_by'], f'{best} becomes cheaper than waiting', f'By now, {action_word}.'))
    else:
        steps.append(('2100', 'Waiting stays cheaper with these settings',
                      f'Keep {best.lower()} ready as the fallback and re-check every few years.'))
    steps.append((t['first_loss'], 'First building or street reached if nothing is done', ''))
    steps.sort(key=lambda x: int(x[0]))
    items = ''.join(f'<li><span class="yr">{y}</span><div><b>{title}</b><p class="small">{text}</p></div></li>'
                    for y, title, text in steps)
    html(f'<ol class="timeline">{items}</ol>')
    html(f"""<div class="trigger"><div class="eyebrow">Warning sign to watch for</div>
    <p>Don't just wait for the date. Act when the cliff edge or shoreline gets within about
    <b>{t['distance_trigger_ft']} ft</b> of the first building. That's {s['retreat_lead_years']} years of erosion
    at {t['rate_ft_per_year']} ft per year, the time needed to plan and carry out {best.lower()}.</p></div>""")

    phased = engine.best_pathway(props, s)
    single = result['totals'][best]
    gap = phased['total'] / single - 1
    verdict = (f"That's <b>{-gap:.0%} cheaper</b> than {best.lower()} on its own." if gap < 0 else
               f"That's {gap:.0%} more than {best.lower()} on its own, so starting with sand doesn't pay off here.")
    html(f"""<div class="phased"><div class="eyebrow">Phased option</div>
    <p><b>Add sand every {phased['every']} years until {phased['switch_year']}, then
    {phased['then'].lower().replace('do nothing', 'let erosion continue')}.</b>
    About {money(phased['refill_cost'])} per refill. Total {money(phased['total'])} in today's dollars. {verdict}</p>
    <p class="small">The tool tried switching every 5 years from {engine.BASE_YEAR + 5} to 2095, to every option,
    and this was the cheapest phased plan.</p></div>""")


@st.cache_data(persist='disk', show_spinner=False)
def find_on_map(names, city):
    import geo
    return geo.geocode_many(list(names), city)


def map_tab(props, s):
    import mapview
    city = s.get('city')
    missing = props[props['Lat'].isna()]['Name'] if 'Lat' in props else props['Name']
    coords = {}
    if len(missing):
        if not isinstance(city, str) or not city:
            st.info('Add the city and state to place these homes on the map.')
            return
        with st.spinner('Finding the homes on the map (first time only)...'):
            coords = find_on_map(tuple(missing), city)
    deck, old_year = mapview.build(props, s, coords, shorelines())
    if deck is None:
        st.warning("Couldn't place these addresses on the map right now.")
        return
    st.pydeck_chart(deck, height=520)
    bands = ''.join(f'<span><i class="dot" style="background:rgb({c[0]},{c[1]},{c[2]})"></i>{label}</span>'
                    for _, label, c in mapview.BANDS)
    lines = ''.join(f'<span><i class="line" style="background:rgb({c[0]},{c[1]},{c[2]})"></i>{label}</span>'
                    for label, (c, _) in [(f'{old_year or "Older"} shoreline', mapview.LINES['old']),
                                          ('2016 shoreline', mapview.LINES['2016']),
                                          ('Projected 2050', mapview.LINES['2050']),
                                          ('Projected 2100', mapview.LINES['2100'])])
    html(f'<div class="legend"><b>Homes reached</b>{bands}</div><div class="legend"><b>Shorelines</b>{lines}</div>')
    html('<p class="small">Projected shorelines move the 2016 line inland at the current erosion speed. '
         'Homes measured to a cliff edge can be reached before the shoreline arrives.</p>')


def affected_tab(props, s):
    """Who loses what under each option: homes, the public beach, and the tax base."""
    table, totals = engine.who_is_affected(props, s)
    city_share = totals['tax'] * engine.CITY_SHARE_OF_BASE_TAX
    renters = (f"{totals['in_apartments']:,.0f} of them live in apartment buildings, so most are renters."
               if totals['in_apartments'] else 'All are single homes.')
    html(f"""<div class="impact">
      <div><h4>Households</h4><p><b>{totals['households']:,.0f}</b> lose their homes by 2100 if nothing is
        done. {renters}</p></div>
      <div><h4>Property tax</h4><p>Up to <b>{money(totals['tax'])} a year</b> stops coming in once those homes
        are gone. The city's own share is roughly <b>{money(city_share)} a year</b>; the rest goes to the county,
        schools and special districts.</p></div>
      <div><h4>Beach lost</h4><p>A wall would leave no public beach by <b>{totals['beach_gone']}</b>, taking
        away about <b>{s['beach_visits']:,.0f} beach visits a year</b>.</p></div>
    </div>""")

    rows = ''.join(
        f"<tr><td><b>{r['Option']}</b></td><td>{r['Households displaced by 2100']:,.0f}"
        f"{' (' + r['When'] + ')' if r['When'] != '-' else ''}</td><td>{r['Public beach']}</td>"
        f"<td>{money(r['Property tax base lost ($/yr)']) + '/yr' if r['Property tax base lost ($/yr)'] else 'none'}</td>"
        f"<td>{r['Street']}</td></tr>"
        for _, r in table.iterrows())
    html(f"""<h4 class="sub">Option by option</h4><table class="compare"><thead><tr><th>Option</th>
    <th>Households who have to move</th><th>Public beach</th><th>Tax base lost</th><th>Street</th></tr></thead>
    <tbody>{rows}</tbody></table>""")
    html('<p class="small">Property tax: California limits the base rate to 1% of a home\'s assessed value '
         '(Proposition 13), shared by the county, city, schools and special districts. Cities get about 20% on '
         'average statewide (Legislative Analyst\'s Office), though it varies a lot by city. This uses market '
         'value, and homes owned for years are assessed lower, so treat it as an upper limit. Voter-approved '
         'bonds add a little on top and aren\'t included.</p>')


# ---------- Tool page ----------
def tool():
    html('<div class="page-tool"></div>')
    if not st.session_state.get('demo_offered'):
        st.session_state.demo_offered = True
        demo_offer()

    top = st.columns([1, 4, 1.3])
    top[0].button('← Home', on_click=go, args=('home',))
    top[1].markdown('<div class="tool-title">Coastal Erosion Decision Tool</div>', unsafe_allow_html=True)
    top[2].button('▶ Watch demo', on_click=start_demo, width='stretch')

    st.session_state.setdefault('area', DEMO_AREA)
    area = st.segmented_control('Area', list(EXAMPLES) + [OWN], key='area',
                                label_visibility='collapsed') or DEMO_AREA
    if area == OWN:
        loaded = own_area()
        if loaded is None:
            return
        name, props, base = loaded
    else:
        name, props, base = engine.load_area(os.path.join(AREAS, EXAMPLES[area]))

    left, right = st.columns([1, 2.3], gap='large')
    with left:
        s = assumption_panel(base, area)
    result = engine.run_scenario(props, s)
    at_risk = engine.at_risk_by_decade(props, s)
    sens = engine.sensitivity(props, s)
    tests = len(sens) - 1
    flips = int((sens['Answer flips?'] == 'YES').sum())

    with right:
        if st.session_state.get('demo_step'):
            demo_banner(demo_steps(name, props, result, flips, tests))
        if result['act_now']:
            third = f"<div><b>{money(result['savings'])}</b><span>saved vs. waiting</span></div>"
        else:
            gap = result['totals'][result['best_action']] / result['totals']['Do nothing'] - 1
            third = f"<div><b>{gap:.0%}</b><span>waiting is cheaper than {result['best_action'].lower()}</span></div>"
        with st.container(key='result'):
            html(f"""<div class="eyebrow">{name}</div><h2>{result['headline']}</h2>
            <p class="lead">{result['detail']}</p>
            <div class="stats"><div><b>{result['plan_by']}</b><span>start planning by</span></div>
            <div><b>{result['first_loss']}</b><span>first loss if waiting</span></div>{third}</div>
            <p class="small holds">Same answer in {tests - flips} of {tests} what-if tests, each changing one
            assumption.</p>""")
            with st.expander('See the what-if tests'):
                html(what_if_list(sens))

        with st.container(key='details'):
            tabs = st.tabs(['Plan & triggers', 'Map', "Who's affected", 'Cost over time', "What's at risk"])
            with tabs[0]:
                plan_tab(props, s, result)
            with tabs[1]:
                map_tab(props, s)
            with tabs[2]:
                affected_tab(props, s)
            with tabs[3]:
                st.pyplot(report.cost_chart(result, dark=True))
            with tabs[4]:
                if at_risk.empty:
                    st.write('Nothing is reached by erosion before 2100 with these settings.')
                else:
                    st.pyplot(report.losses_chart(at_risk, dark=True))
                    st.dataframe(at_risk.drop(columns='Decade'), hide_index=True, width='stretch',
                                 column_config={'Value ($)': st.column_config.NumberColumn(format='$%,.0f'),
                                                'Erosion rate (ft/yr)': st.column_config.NumberColumn(format='%.2f')})
        st.download_button('📄 Download a report of this answer',
                           report.build_report(name, result, at_risk, sens, 'Custom'),
                           f"{name} report.html", mime='text/html')


# ---------- Route to the current page ----------
load_style()
if st.session_state.get('page', 'home') == 'tool':
    tool()
else:
    home()
