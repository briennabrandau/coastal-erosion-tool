"""Web app. Two pages:
  home - full-screen beach, title and "Get started"; scroll down for what the tool does and why
  tool - pick an area, move the sliders, see the answer. A Malibu demo is offered on arrival.

Run it with:  streamlit run app.py
"""
import base64
import os
import time

import pandas as pd
import streamlit as st



def load_fresh(names):
    """Import the tool's own modules, reloading any whose file changed since it was last loaded.

    The hosted app keeps modules in memory between updates, so without this a new engine.py or
    buildings.py pushed to GitHub isn't used until the app is rebooted."""
    import importlib
    for name in names:   # dependencies first, so modules that import them get the new version
        module = importlib.import_module(name)
        changed = os.path.getmtime(module.__file__)
        if getattr(module, '_file_time', changed) != changed:
            module = importlib.reload(module)
        module._file_time = changed


load_fresh(['engine', 'geo', 'validate', 'report', 'cosmos', 'cliffs', 'bluff', 'armor', 'parcels', 'buildings', 'mapview', 'market', 'values'])
import engine   # noqa: E402
import report   # noqa: E402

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
# Where each home's erosion rate comes from: measured history, or USGS CoSMoS-COAST projections
RATE_SOURCES = ['Measured, 1998 to 2016', 'Projected: 0.5 m sea-level rise by 2100',
                'Projected: 1 m sea-level rise by 2100', 'Projected: 2 m sea-level rise by 2100']
RATE_SOURCE_CM = {RATE_SOURCES[1]: 50, RATE_SOURCES[2]: 100, RATE_SOURCES[3]: 200}
# Where the "Send feedback" links go. Swap in a Google Form link if you'd rather not require a GitHub account.
FEEDBACK_URL = 'https://github.com/briennabrandau/coastal-erosion-tool/issues/new'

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

st.set_page_config(page_title='California Coastal Erosion Decision Tool', page_icon=os.path.join(HERE, 'assets', 'icon.png'),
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


def signed(amount):
    return money(amount) if amount >= 0 else f"−{money(-amount)}"


def go(page):
    st.session_state.page = page


def load_style():
    """Page styles, with the beach picture embedded (a photo at assets/beach.jpg wins over the drawing)."""
    photo, drawing = os.path.join(HERE, 'assets', 'beach.jpg'), os.path.join(HERE, 'assets', 'beach.svg')
    path, mime = (photo, 'image/jpeg') if os.path.exists(photo) else (drawing, 'image/svg+xml')
    with open(path, 'rb') as f:
        beach = f"data:{mime};base64,{base64.b64encode(f.read()).decode()}"
    fonts = ''
    for family, weight, file in [('Sora', 100, 'sora-latin-100'), ('Sora', 300, 'sora-latin-300'), ('Sora', 600, 'sora-latin-600'),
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


@st.cache_resource(show_spinner=False)
def cliff_data():
    """USGS cliff edges and retreat rates for the whole California coast (None if the files are missing)."""
    import cliffs
    return cliffs.load(os.path.join(HERE, 'cliffs'))


def template_settings():
    """Default settings from the blank template (blank ones come back as NaN)."""
    table = pd.read_excel(os.path.join(AREAS, 'BLANK_Area_Template.xlsx'), sheet_name='Settings')
    return dict(zip(table['Setting'], table['Value']))


# ---------- Home page ----------
def home():
    html('<div class="page-home"></div>')
    with st.container(key='hero'):
        html("""<div class="side-state" aria-hidden="true">California</div>
        <div class="soon">* Soon to expand to more coasts</div>
        <div class="eyebrow">California coast · 2026 to 2100</div>
        <h1>Coastal Erosion<br>Decision Tool</h1>
        <p class="tagline">Build a wall, move back, or wait?</p>
        <p class="lead">A free tool that prices every option for a stretch of eroding coast,
        and tells you which is cheapest and when to start.</p>""")
        st.button('Get started →', type='primary', on_click=go, args=('tool',))
        html('<div class="scroll-hint">Scroll to learn more ↓</div>')

    with st.container(key='below'):
        html("""<div class="eyebrow">What the tool does</div>
        <h2>It compares five choices, year by year, through 2100</h2>
        <p class="lead">When erosion is heading toward homes and streets, a town can wait, build a rock
        revetment, build a concrete seawall, keep adding sand to the beach, or buy homes out and move back.
        The tool adds up what each one would cost every year until 2100, in today's dollars, shows which is
        cheapest, and checks whether adding sand first, then switching, would cost less.</p>""")
        steps = [
            ('Measure', 'Each home is measured against USGS shoreline surveys from 1998 to 2016 and lidar '
             'ground scans: how far it is from the coast or the cliff top, how fast the coast is moving there, '
             'and whether a seawall already stands in front.'),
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
        left, right, _ = st.columns([1, 1.6, 4])
        left.button('Get started →', type='primary', on_click=go, args=('tool',), key='start-2')
        right.button('Methods & limitations', on_click=go, args=('methods',), key='methods-home')
        footer()


def footer():
    html(f"""<div class="footer">A screening tool: estimates from public data, not engineering advice.
    Data: USGS California shorelines 1998–2016 · City of Pacifica sea-level rise studies (2018) ·
    California Coastal Commission beach valuation (2015). Built as a student capstone project.
    <a href="{FEEDBACK_URL}" target="_blank">Send feedback or report a problem</a></div>""")


# ---------- Methods page ----------
def defaults_table():
    """Every default value, what it means and where it comes from (read from the blank template)."""
    table = pd.read_excel(os.path.join(AREAS, 'BLANK_Area_Template.xlsx'), sheet_name='Settings')
    table = table.dropna(subset=['Setting', 'What it means'])   # skips the template's instruction line
    table = table[~table['Setting'].isin(['area_name', 'city'])]
    rows = ''
    for _, r in table.iterrows():
        default = 'set for each area' if pd.isna(r['Value']) else f"{r['Value']:,g} {r['Unit']}"
        source = '' if pd.isna(r['Where to get it']) else r['Where to get it']
        rows += f"<tr><td>{r['What it means']}</td><td>{default}</td><td>{source}</td></tr>"
    return (f'<table class="compare"><thead><tr><th>Setting</th><th>Default</th><th>Source</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>')


def methods():
    html('<div class="page-tool"></div>')
    top = st.columns([1, 4, 1.3])
    top[0].button('← Home', on_click=go, args=('home',), key='methods-back')
    top[1].markdown('<div class="tool-title">Methods &amp; limitations</div>', unsafe_allow_html=True)
    top[2].button('Open the tool →', type='primary', on_click=go, args=('tool',), width='stretch')
    with open(os.path.join(HERE, 'METHODS.md')) as f:
        text = f.read()
    before, after = text.split('## How we checked it')
    with st.container(key='card-methods'):
        st.markdown(before)
        st.markdown('## Default values')
        html(defaults_table())
        st.markdown('## How we checked it' + after)
    footer()


# ---------- Shareable links ----------
def load_shared_link():
    """When someone opens a shared link, apply its page, area and slider settings once."""
    if st.session_state.get('link_loaded'):
        return
    st.session_state.link_loaded = True
    q = st.query_params
    if q.get('page') in ('tool', 'methods'):
        st.session_state.page = q['page']
        st.session_state.demo_offered = True   # skip the welcome pop-up on shared links
    area = q.get('area')
    if area == OWN:
        select_area(NEW_TAB)
    if area in EXAMPLES:
        select_area(area)
        by_cm = {str(cm): name for name, cm in RATE_SOURCE_CM.items()}
        if q.get('rates') in by_cm:
            st.session_state[f'rates-{area}'] = by_cm[q['rates']]
        for setting, label, low, high, step, unit in SLIDERS + ADVANCED:
            if setting in q:
                whole = isinstance(step, int) and unit != 'x'
                value = min(max(float(q[setting]), low), high)
                st.session_state[f'slider-{setting}-{area}'] = int(value) if whole else value


def save_to_link(area):
    """Keep the page address in step with the current area and any changed sliders, so it can be shared."""
    params = {'page': 'tool', 'area': OWN if is_own(area) else area}
    defaults = st.session_state.get('slider_defaults', {})
    if not is_own(area):
        for setting, *_ in SLIDERS + ADVANCED:
            key = f'slider-{setting}-{area}'
            if key in st.session_state and st.session_state[key] != defaults.get(key):
                params[setting] = str(st.session_state[key])
        source = st.session_state.get(f'rates-{area}', RATE_SOURCES[0])
        if source != RATE_SOURCES[0]:
            params['rates'] = str(RATE_SOURCE_CM[source])
    if dict(st.query_params) != params:
        st.query_params.from_dict(params)


# ---------- Demo ----------
@st.dialog('Welcome to the tool', on_dismiss='rerun')   # closing it with X also loads the tool
def demo_offer():
    st.write('Want a 30-second walkthrough? The demo uses **Broad Beach in Malibu**: 48 beachfront homes '
             'where the tool decides between waiting, a wall, and moving back.')
    left, right = st.columns(2)
    # callbacks, so the choice takes effect however the page reruns
    if left.button('▶ Watch the demo', type='primary', width='stretch', on_click=start_demo):
        st.rerun()
    if right.button("Skip, I'll explore", width='stretch'):
        st.rerun()


def start_demo():
    st.session_state.demo_step = 1
    select_area(DEMO_AREA)
    reset_sliders()   # start the demo from the default numbers


# ---------- Area tabs: the examples plus any number of your own areas ----------
NEW_TAB = '＋ New area'
# Everything that describes one of your own areas; swapped in and out when you switch tabs
OWN_KEYS = ['own_props', 'own_name', 'own_pending', 'own-length', 'own-street-ft', 'own-beach-ft', 'own-visits',
            'own-starts', 'own-wall', 'county-street', 'county-city', 'county-name', 'county-state', 'county-ft',
            'county_note', 'value_note', 'finder_source', 'paste_note', 'typical-value', 'pasted-page',
            'measure_note']


def is_own(area):
    return str(area).startswith('own-')


def tabs():
    return st.session_state.setdefault('tabs', list(EXAMPLES))


def tab_label(area):
    """What a tab shows: the example's name, or your area's name (from the street and city once typed)."""
    if area == NEW_TAB or not is_own(area):
        return area
    saved = st.session_state if area == st.session_state.get('active_area') else \
        st.session_state.get('own_areas', {}).get(area, {})
    street, town = saved.get('county-street', ''), saved.get('county-city', '')
    named = saved.get('own_name') or ', '.join(x.strip().title() for x in (street, town) if x and x.strip())
    if not named:
        return f"New area {area.split('-')[1]}"
    earlier = [t for t in tabs()[:tabs().index(area)] if is_own(t)] if area in tabs() else []
    same = sum(1 for t in earlier if tab_label_plain(t) == named)
    return f'{named} ({same + 1})' if same else named


def tab_label_plain(area):
    """An own area's name without the number added to tell repeats apart."""
    saved = st.session_state if area == st.session_state.get('active_area') else \
        st.session_state.get('own_areas', {}).get(area, {})
    street, town = saved.get('county-street', ''), saved.get('county-city', '')
    return saved.get('own_name') or ', '.join(x.strip().title() for x in (street, town) if x and x.strip())


def select_area(new):
    """Switch tabs: put away the current own area's details, bring out the new one's."""
    state = st.session_state
    store = state.setdefault('own_areas', {})
    current = state.get('active_area')
    if is_own(current):
        store[current] = {k: state[k] for k in OWN_KEYS if k in state}
    for k in OWN_KEYS + ['own-table']:
        state.pop(k, None)
    if new == NEW_TAB:
        state['own_count'] = state.get('own_count', 0) + 1
        new = f"own-{state['own_count']}"
        store[new] = {}
    if new not in tabs():   # examples go back in their usual order, your areas at the end
        examples = [t for t in EXAMPLES if t in tabs() or t == new]
        state['tabs'] = examples + [t for t in tabs() if is_own(t)] + ([new] if is_own(new) else [])
    if is_own(new):
        for k, v in store.get(new, {}).items():
            state[k] = v
    state['area'] = state['active_area'] = new


def on_tab_change():
    select_area(st.session_state.get('area') or st.session_state.get('active_area') or DEMO_AREA)


def close_tab(area):
    """Close a tab. Examples can be brought back; your own areas are deleted."""
    remaining = [t for t in tabs() if t != area]
    st.session_state['tabs'] = remaining
    st.session_state.get('own_areas', {}).pop(area, None)
    if area == st.session_state.get('active_area'):
        st.session_state['active_area'] = None   # nothing to put away
        for k in OWN_KEYS + ['own-table']:
            st.session_state.pop(k, None)
        select_area(remaining[0] if remaining else NEW_TAB)


def area_tabs():
    """The row of area tabs, with a menu to close the current one or bring back an example."""
    st.session_state.setdefault('area', DEMO_AREA)
    st.session_state.setdefault('active_area', st.session_state['area'])
    if st.session_state['area'] not in tabs() + [NEW_TAB]:
        select_area(st.session_state['area'])
    bar, menu = st.columns([10, 1], vertical_alignment='center')
    area = bar.segmented_control('Area', tabs() + [NEW_TAB], key='area', format_func=tab_label,
                                 on_change=on_tab_change, label_visibility='collapsed') \
        or st.session_state['active_area']
    with menu.popover('⋯', width='stretch'):
        st.button(f'✕ Close “{tab_label(area)}”', on_click=close_tab, args=(area,), key='close-tab',
                  width='stretch')
        hidden = [e for e in EXAMPLES if e not in tabs()]
        for example in hidden:
            st.button(f'↺ Show {example}', on_click=select_area, args=(example,), key=f'show-{example}',
                      width='stretch')
        if is_own(area):
            html('<p class="small">Closing one of your own areas deletes it.</p>')
    return area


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
        key = f'rates-{area}'
        st.session_state.setdefault(key, RATE_SOURCES[0])
        s['rate_source'] = st.selectbox('Erosion rates from', RATE_SOURCES, key=key,
                                        help='Measured: how fast the coast moved 1998 to 2016 (USGS). '
                                             'Projected: USGS CoSMoS-COAST model of the shoreline in 2100 '
                                             'with that much sea-level rise.')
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
TYPICAL_BEACH_FT = 35    # middle of the three tested areas (20, 36 and 44 ft)
VISITS_PER_FT = 2.7      # beach visits per foot of coast, middle of the tested areas (0.7, 2.7 and 20)


def visits_guess(length_ft):
    return int(round(length_ft * VISITS_PER_FT, -2))


WALL_LIFE = 20   # years an existing wall is assumed to keep holding (the tool's rebuild cycle for new walls)
# How long an existing wall keeps holding, by its condition (years from now)
WALL_CONDITIONS = {'Holding up (fails in about 20 years)': WALL_LIFE,
                   'Aging, needs repair (fails in about 10 years)': 10,
                   'Failing now (rocks falling, damaged)': 0}


def set_wall_condition():
    st.session_state['own-starts'] = engine.BASE_YEAR + WALL_CONDITIONS[st.session_state['own-wall']]


def armor_guess(props):
    """If mapped armoring protects most of the homes, start erosion when it's expected to fail."""
    if 'Armoring' not in props or props['Armoring'].notna().sum() < max(1, len(props) / 2):
        return {}
    return {'own-starts': engine.BASE_YEAR + WALL_LIFE, 'own-wall': next(iter(WALL_CONDITIONS))}


def armor_message(props):
    n = int(props['Armoring'].notna().sum()) if 'Armoring' in props else 0
    if not n:
        return ''
    example = props['Armoring'].dropna().iloc[0]
    held = (f" Erosion is set to start in {engine.BASE_YEAR + WALL_LIFE}, about {WALL_LIFE} years from now, when "
            "that protection is assumed to fail; set the wall's condition below if you know it." if n >= max(1, len(props) / 2) else '')
    return (f" {n} have a mapped seawall or revetment in front (Coastal Commission inventory), "
            f"e.g. {example}.{held}")


def area_guesses(props, street_name, town):
    """Educated guesses for the area-wide numbers, from the homes found or measured:
    street-to-shoreline from where the street is, beach width from cliff edges (when entered),
    and visits from the coast length."""
    import geo
    guesses = {}
    if street_name and town:
        spot = geo.geocode(f'{street_name}, {town}, CA')
        if spot:
            distance, _ = geo.measure(shorelines(), *spot)
            if 0 < distance < 5000:
                guesses['own-street-ft'] = int(round(distance, -1))
    both = props.dropna(subset=['Distance (ft)', engine.CLIFF_COLUMN]) if engine.CLIFF_COLUMN in props else props.iloc[:0]
    if not both.empty:   # beach = from the waterline back to the cliff
        gap = float((both['Distance (ft)'] - both[engine.CLIFF_COLUMN]).median())
        if 0 < gap < 2000:
            guesses['own-beach-ft'] = int(round(gap))
    placed = props.dropna(subset=['Lon', 'Lat']) if {'Lon', 'Lat'} <= set(props.columns) else props.iloc[:0]
    length = coast_length_ft(placed) if len(placed) else None
    if length:
        guesses['own-length'] = min(length, MAX_LENGTH_FT)
        guesses['own-visits'] = visits_guess(length)
    return guesses


def own_area():
    """Lets someone describe their own stretch of coast. Returns (name, props, settings) or None."""
    defaults = template_settings()
    if 'own_props' not in st.session_state:
        st.session_state.own_props = pd.DataFrame({
            'Name': pd.Series(dtype=str), 'Value ($)': pd.Series(dtype=float),
            engine.CLIFF_COLUMN: pd.Series(dtype=float), 'Distance (ft)': pd.Series(dtype=float),
            engine.RATE_COLUMN: pd.Series(dtype=float), 'Square feet': pd.Series(dtype=float),
            engine.UNITS_COLUMN: pd.Series(dtype=float), 'Lat': pd.Series(dtype=float),
            'Lon': pd.Series(dtype=float), 'Source': pd.Series(dtype=str)})
    with st.container(key='own'):
        html('<h3>Describe your stretch of coast</h3><p class="small">List the homes, then click Measure to '
             'look up how far each is from the shore and how fast the coast is moving there.</p>')
        # Where the coast is: used to find homes and to look up typed-in addresses
        a, b, c, d = st.columns(4)
        street_name = street = a.text_input('Street', placeholder='e.g. Cliff Dr', key='county-street')
        town = b.text_input('City', placeholder='e.g. Capitola', key='county-city')
        county = c.text_input('County', placeholder='e.g. Santa Cruz', key='county-name')
        st.session_state.setdefault('county-state', 'California')
        state = d.text_input('State', key='county-state')
        if state.strip().lower() not in ('california', 'ca'):
            st.warning('The shoreline data only covers California, so this works for California streets only.')
        city = f"{town.strip()}, {'CA' if state.strip().lower() in ('california', 'ca') else state.strip()}" \
            if town.strip() else ''
        # The area's name is just a label for the results and report: filled in from the street and city
        suggested = ', '.join(x.strip().title() for x in (street, town) if x.strip())
        name = st.text_input('Name of the area', value=st.session_state.get('own_name') or suggested,
                             placeholder='Filled in from the street and city')
        st.session_state.own_name = name if name != suggested else ''
        county_finder(street, town, county)
        table = st.data_editor(
            st.session_state.own_props, num_rows='dynamic', width='stretch', key='own-table',
            column_order=['Name', 'Value ($)', engine.CLIFF_COLUMN, 'Distance (ft)', engine.RATE_COLUMN,
                          engine.UNITS_COLUMN, 'Armoring'],
            column_config={
                'Name': st.column_config.TextColumn('Street address', required=True),
                'Value ($)': st.column_config.NumberColumn('Value ($)', format='$%,.0f', min_value=0),
                engine.CLIFF_COLUMN: st.column_config.NumberColumn(
                    'Cliff edge (ft, optional)', help='On a bluff: building to cliff edge, measured in Google Maps'),
                'Distance (ft)': st.column_config.NumberColumn('To shoreline (ft)', disabled=True),
                engine.RATE_COLUMN: st.column_config.NumberColumn('Erosion (ft/yr)', format='%.2f', disabled=True),
                engine.UNITS_COLUMN: st.column_config.NumberColumn('Housing units', min_value=1),
                'Armoring': st.column_config.TextColumn('Wall in front', disabled=True,
                                                        help='Seawall or revetment between the home and the water, '
                                                             'from the Coastal Commission armoring inventory'),
            })
        # Area-wide numbers. Each starts from an educated guess and is updated when homes are found or measured.
        for key, value in st.session_state.pop('own_pending', {}).items():
            st.session_state[key] = value
        st.session_state.setdefault('own-length', 1000)
        st.session_state['own-length'] = min(max(st.session_state['own-length'], 50), MAX_LENGTH_FT)   # walls can't be free
        st.session_state.setdefault('own-street-ft', 200)
        st.session_state.setdefault('own-beach-ft', TYPICAL_BEACH_FT)
        st.session_state.setdefault('own-visits', visits_guess(st.session_state['own-length']))
        st.session_state.setdefault('own-starts', 2016)
        if 'Armoring' in table and table['Armoring'].notna().sum() >= max(1, len(table) / 2):
            st.session_state.setdefault('own-wall', next(iter(WALL_CONDITIONS)))
            st.selectbox('Condition of the wall in front', list(WALL_CONDITIONS), key='own-wall',
                         on_change=set_wall_condition,
                         help='Sets the year erosion reaches the homes. A wall that is already failing (rocks '
                              'falling, a permit to rebuild it) protects nothing for long; check local news and '
                              'Coastal Commission permits.')
        c, d, e = st.columns(3)
        length = c.number_input('Length of coast (ft)', 50, MAX_LENGTH_FT, step=100, key='own-length',
                                help='How long this stretch is along the shore. Walls are priced per foot, so this '
                                     'sets what a wall costs. Filled in from the homes found.')
        street = d.number_input('Street to shoreline (ft)', 0, 5000, step=10, key='own-street-ft',
                                help='How far the road is from the shoreline. Sets the year erosion reaches the '
                                     'street, after which the road and pipes count as a cost of waiting. Measured '
                                     'from the street’s location when you find or measure homes.')
        beach_width = e.number_input('Beach width today (ft)', 0, 2000, step=5, key='own-beach-ft',
                                     help='How wide the sand is now. A wall squeezes the beach in front of it, and this '
                                          f'sets the year it’s gone. Starts at {TYPICAL_BEACH_FT} ft (typical of the '
                                          'tested areas); worked out from cliff edges when you enter them.')
        visits = c.number_input('Beach visits per year', 0, 10_000_000, step=500, key='own-visits',
                                help='Trips people make to this beach a year. Each is worth the “value of one '
                                     'beach visit” slider, and lost visits count as a cost of a wall. Estimated '
                                     f'from the coast length ({VISITS_PER_FT:g} visits per foot, the middle of the '
                                     'tested areas); use a city count if you have one.')
        starts = d.number_input('Year erosion reaches assets', 2016, 2100, key='own-starts',
                                help='When the coast starts eating into homes and streets. Leave at 2016 if it’s '
                                     'eroding now; if an old wall holds it back, enter the year it should fail.')
        if e.button('📍 Measure addresses', type='primary', disabled=not city or table.empty,
                    width='stretch'):
            import geo
            bar = st.progress(0.0)
            props, _, not_found = geo.auto_measure(table, city, shorelines(),
                                                   progress=lambda f, text: bar.progress(f, text))
            bar.empty()
            placed = props.dropna(subset=['Lon', 'Lat']) if 'Lon' in props else props.iloc[0:0]
            regions = geo.nearby_regions(shorelines(), list(zip(placed['Lon'], placed['Lat']))) \
                if len(placed) else shorelines()
            props, _ = geo.fill_cliffs(props, regions, cliff_data(), outlines=building_outlines(props),
                                       progress=lambda f, text: bar.progress(f, text=text))
            props, _ = geo.find_armoring(props, regions)
            st.session_state.own_props = props
            st.session_state.own_pending = {**area_guesses(props, street_name, town), **armor_guess(props)}
            st.session_state.measure_note = ("Couldn't find on the map: " + ', '.join(not_found)) if not_found else ''
            st.rerun()
        if st.session_state.get('measure_note'):
            st.warning(st.session_state.measure_note)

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
    return name, ready.reset_index(drop=True), s


FRONTAGE_FT = 60   # shoreline in front of one building, when the homes are too close together to measure
MAX_LENGTH_FT = 600_000   # about 115 miles: longer than any one stretch someone would study at once


def coast_length_ft(homes):
    """Rough length of coast covered by a set of homes: the distance between the two farthest apart,
    but at least one building's frontage per separate location (condos at one spot count once)."""
    import geo
    points = geo.gpd.GeoSeries(geo.gpd.points_from_xy(homes['Lon'], homes['Lat']), crs=4326).to_crs(geo.CA_CRS)
    xs, ys = points.x, points.y
    span = max(xs.max() - xs.min(), ys.max() - ys.min()) * geo.FT_PER_M   # along the main direction
    buildings = len({(round(x), round(y)) for x, y in zip(xs, ys)})
    return int(round(max(span, buildings * FRONTAGE_FT), -1))


def local_prices(name):
    """{ZIP: number} from a file in data/ (saved monthly by a GitHub Action), or None if it's missing."""
    path = os.path.join(HERE, 'data', name)
    if not os.path.exists(path):
        return None
    table = pd.read_csv(path, dtype={'zip': str})
    return dict(zip(table['zip'].str.zfill(5), table.iloc[:, 1]))


@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False)
def zillow_zip_values():
    import market
    return local_prices('ca_zip_typical_home.csv') or market.zip_values('CA')


@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False)
def zillow_kind_values(kind):
    import market
    return (local_prices(f'ca_zip_typical_{kind}.csv')
            or market.zip_values_for(market.ZILLOW_KIND_URLS[kind], 'CA'))


@st.cache_data(persist='disk', show_spinner=False)
def rentcast_estimate(address, key):
    import market
    return market.rentcast_value(address, key)


def safely(load, default):
    try:
        return load()
    except Exception:
        return default


def building_outlines(homes, pad=0.0005):
    """OpenStreetMap building outlines around these homes, or None if it's busy (they're optional)."""
    import buildings
    placed = homes.dropna(subset=['Lon', 'Lat']) if 'Lon' in homes else homes.iloc[0:0]
    if placed.empty:
        return None
    return safely(lambda: buildings.footprints(placed['Lat'].min() - pad, placed['Lon'].min() - pad,
                                               placed['Lat'].max() + pad, placed['Lon'].max() + pad), None)


def fill_market_values(found, street, town, step=lambda fraction, text: None, outlines=None):
    """Fill blank values automatically, most accurate first:
    1. RentCast's per-home estimate (when a key is saved)
    2. houses: Zillow's low/middle/high typical values for the ZIP, placed by each home's size
    3. condos and anything left: Zillow's typical value for the ZIP, scaled by lot size
    Returns (table, one-line note of what was filled)."""
    import buildings
    import geo
    import market
    import values
    found = found.copy()
    for column in ('ZIP', 'Square feet'):
        if column not in found:
            found[column] = None
    counts = {}

    def put(i, value, source, label):
        found.at[i, 'Value ($)'] = round(value, -3)
        found.at[i, 'Source'] = source
        counts[label] = counts.get(label, 0) + 1

    # ZIP codes for homes the map didn't give one
    if found['ZIP'].isna().any():
        street_zip = geo.zip_of(f'{street}, {town}, CA')
        found['ZIP'] = found['ZIP'].fillna(street_zip) if street_zip else found['ZIP']

    key = market.rentcast_key(st.secrets)
    if key:
        todo = found.index[found['Value ($)'].isna()][:market.MAX_LOOKUPS]
        for n, i in enumerate(todo):
            step(0.45 + 0.2 * n / max(len(todo), 1),
                 f'Step 4 of 4: market estimate for home {n + 1} of {len(todo)} (RentCast)...')
            address = f"{found.at[i, 'Name']}, {town}, CA {found.at[i, 'ZIP'] or ''}".strip()
            value = safely(lambda: rentcast_estimate(address, key), None)
            if value:
                put(i, value, 'Market estimate (RentCast)', 'RentCast estimates')

    blank = found['Value ($)'].isna()
    if blank.any():
        step(0.66, 'Step 4 of 4: estimating home sizes from building outlines (OpenStreetMap)...')
        have_lots = 'Lot sqft' in found and found['Lot sqft'].notna().mean() > 0.5
        # building outlines are only worth the wait (OpenStreetMap can be slow) when lot sizes are missing
        if not have_lots and found.loc[blank, 'Square feet'].isna().any() and found['Lat'].notna().any():
            if outlines is None:
                outlines = building_outlines(found)
            sizes = buildings.floor_area_sqft(found, outlines)
            found['Square feet'] = [s if pd.notna(s) else e for s, e in zip(found['Square feet'], sizes)]
        step(0.85, 'Step 4 of 4: getting typical values by ZIP code (Zillow)...')
        tiers = {kind: safely(lambda: zillow_kind_values(kind), {}) for kind in ('house_low', 'house', 'house_high', 'condo')}
        typical = safely(zillow_zip_values, {})
        missing = [] if typical or tiers['house'] else ['Zillow ZIP values']
        if not have_lots and found['Square feet'].notna().sum() == 0:
            missing.append('building sizes (OpenStreetMap)')
        step(0.97, 'Step 4 of 4: filling in values...')
        names = list(found['Name'])
        is_unit = [values.normalize(n) != values.without_unit(n) for n in names]
        lots = list(found['Lot sqft']) if 'Lot sqft' in found else [None] * len(found)
        # houses: ranked by floor area (or lot) within each ZIP, valued along Zillow's low/middle/high tiers
        for zip_code in found['ZIP'].dropna().unique():
            levels = [tiers[k].get(zip_code) for k in ('house_low', 'house', 'house_high')]
            if not all(levels):
                continue
            rows = [i for i, u in zip(found.index, is_unit)
                    if not u and found.at[i, 'ZIP'] == zip_code and pd.isna(found.at[i, 'Value ($)'])]
            by_area = [found.at[i, 'Square feet'] if pd.notna(found.at[i, 'Square feet']) else None for i in rows]
            measure, what = (by_area, 'floor area') if sum(1 for x in by_area if x) >= 3 else \
                ([lots[found.index.get_loc(i)] for i in rows], 'lot size')
            measure = [x if x is not None and pd.notna(x) and x > 0 else None for x in measure]
            for i, value in zip(rows, market.house_values(measure, *levels)):
                if value:
                    put(i, value, f'Zillow house values for ZIP {zip_code} (low ${levels[0]:,.0f}, middle '
                                  f'${levels[1]:,.0f}, high ${levels[2]:,.0f}), placed by {what}',
                        "Zillow's house values for the ZIP code, by size")
        # condos and apartments, and anything left: typical value for the ZIP, scaled by lot share
        factor = dict(zip(found.index, market.size_factors(names, lots)))
        for i, unit in zip(found.index, is_unit):
            if pd.notna(found.at[i, 'Value ($)']):
                continue
            zip_code = found.at[i, 'ZIP']
            table = tiers['condo'] if unit else tiers['house']
            base = table.get(zip_code) or typical.get(zip_code)
            if base:
                kind = 'condo' if unit and zip_code in tiers['condo'] else 'home'
                put(i, base * factor[i], f'Typical {kind} value for ZIP {zip_code} (Zillow)'
                                         + (f', x{factor[i]:.2f} for lot size' if factor[i] != 1.0 else ''),
                    f'typical {kind} value for the ZIP code (Zillow)')
    note = ('Values filled automatically: ' + '; '.join(f'{n} from {k}' for k, n in counts.items()) + '.'
            if counts else '')
    if blank.any() and missing:
        note += f" Couldn't get {', '.join(missing)} this time, so those values are less precise; search again later."
    return found, note


def paste_values():
    """Fill values by pasting a street's page from a real estate site (copied by the person, not fetched)."""
    import values
    with st.expander('Advanced'):
        html('<p><b>Paste values from a real estate site</b></p>')
        html('<p class="small">Open the street on a site like Realtor.com or Zillow (e.g. its property records '
             'page), select all (Cmd/Ctrl + A), copy, and paste here. The tool picks out each address and its '
             'estimated value and fills in the homes it matches. These are market estimates, not assessed '
             'values.</p>')
        text = st.text_area('Pasted page', height=140, key='pasted-page', label_visibility='collapsed',
                            placeholder='4930 Cliff Dr  Capitola, CA 95010  est. $4,500,000 ...')
        if st.button('Use these values', disabled=not text.strip(), key='use-pasted'):
            pasted = values.parse(text)
            table = st.session_state.own_props.copy()
            found = values.match(table['Name'], pasted)
            table['Value ($)'] = [found.get(n, v) for n, v in zip(table['Name'], table['Value ($)'])]
            table['Source'] = [('Market estimate pasted from a real estate site' if n in found else src)
                               for n, src in zip(table['Name'], table['Source'])]
            st.session_state.own_props = table
            st.session_state.paste_note = (f'Found {len(pasted)} values in the pasted text and matched '
                                           f'{len(found)} of your {len(table)} homes.')
            st.rerun()
        if st.session_state.get('paste_note'):
            st.success(st.session_state.paste_note)


def county_finder(street, town, county):
    """Find every home along a street and fill in distances and erosion rates.

    Los Angeles County (including Malibu): values, sizes and housing units from the county's
    parcel records. Other counties: the statewide parcel map, then OpenStreetMap; values typed in."""
    with st.expander('🏠 Find homes automatically'):
        html('<p class="small">Finds every home on the street above and keeps the ones near the shoreline. '
             'In Los Angeles County (including Malibu) it also fills in assessed values from county records; '
             'elsewhere you type the values in.</p>')
        st.session_state.setdefault('county-ft', 400)
        max_ft = st.number_input('Within this far of the shoreline (ft)', 50, 2000, step=50, key='county-ft')
        if st.button('Find homes', disabled=not (street and (town or county)), key='county-go'):
            import buildings
            import geo
            bar = st.progress(0.0, text='Starting...')
            log = st.session_state['finder_log'] = []   # (seconds, step) so slow steps can be spotted
            started = time.time()

            def step(fraction, text):
                bar.progress(min(max(fraction, 0.0), 1.0), text=text)
                log.append((round(time.time() - started, 1), text))
            homes, source = [], 'county'
            if county.strip().lower().replace(' county', '') in ('', 'los angeles', 'la'):
                try:   # Los Angeles County: values, sizes and units from county records
                    step(0.03, 'Step 1 of 4: searching Los Angeles County parcel records...')
                    homes = county_parcels(street, town)
                except Exception:
                    homes = []
            if not homes:
                source = 'state'
                try:   # any California county: addresses and locations from the statewide parcel map
                    step(0.06, 'Step 1 of 4: searching the California parcel map...')
                    homes = state_parcels(street, town, county)
                except Exception:
                    homes = []
            if not homes:
                source = 'osm'
                try:   # last resort: building footprints from OpenStreetMap
                    step(0.1, 'Step 1 of 4: searching OpenStreetMap for buildings along that street...')
                    homes = buildings.homes_near_street(street, town or county)
                except Exception as error:
                    st.error(f"Couldn't reach OpenStreetMap right now ({error}). Try again in a minute.")
                    return
                if homes is None:
                    st.warning(f"Couldn't find a street called \"{street}\" in {town or county}. "
                               "Check the spelling, or try the full name (e.g. Cliff Drive).")
                    return
            step(0.15, f'Step 2 of 4: measuring {len(homes)} homes against the USGS shoreline...')
            # the statewide shorelines cut down to this stretch: same answers, many times faster
            regions = geo.nearby_regions(shorelines(), [(h['Lon'], h['Lat']) for h in homes])
            kept = []
            measured = geo.measure_many(regions, [(h['Lon'], h['Lat']) for h in homes])
            for h, (distance, rate) in zip(homes, measured):
                if distance <= max_ft:
                    kept.append({**h, 'Distance (ft)': distance, engine.RATE_COLUMN: rate})
            if not kept:
                bar.empty()
                st.warning(f'Found {len(homes)} buildings along {street}, but none within {max_ft} ft of the shoreline.')
                return
            found = pd.DataFrame(kept).sort_values('Name').reset_index(drop=True)
            found[engine.CLIFF_COLUMN] = float('nan')
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(1) as pool:   # building outlines download while lidar is checked
                outlines = pool.submit(building_outlines, found)
                found, on_cliffs = geo.fill_cliffs(found, regions, cliff_data(), outlines=outlines,
                                                   progress=lambda f, text: step(0.38 + 0.07 * f, f'Step 3 of 4: {text}...'))
                outlines = outlines.result()
            step(0.45, 'Step 3 of 4: looking for seawalls and revetments (Coastal Commission inventory)...')
            found, armored = geo.find_armoring(found, regions)
            value_note = ''
            if source != 'county':   # no values on these maps: fill them in automatically
                found, value_note = fill_market_values(found, street, town, step, outlines)
            step(1.0, 'Done')
            st.session_state.own_pending = {**area_guesses(found, street, town), **armor_guess(found)}
            st.session_state.own_props = found
            st.session_state.finder_source = source
            st.session_state.value_note = value_note
            st.session_state.county_note = (f"Added {len(found)} {dict(county='homes', state='parcels').get(source, 'buildings')} "
                                            f"within {max_ft} ft of the shoreline, out of {len(homes)} along {street}."
                                            + (f" {on_cliffs} are on a bluff: their distance to the cliff top was "
                                               "found from lidar ground elevation (USGS), with USGS's measured "
                                               "cliff retreat rate."
                                               if on_cliffs else '')
                                            + armor_message(found))
            st.rerun()
        if st.session_state.get('county_note'):
            st.success(st.session_state.county_note)
            if st.session_state.get('finder_source') in ('osm', 'state'):
                where_from = ("California's statewide parcel map" if st.session_state.finder_source == 'state'
                              else 'OpenStreetMap')
                blanks = int(st.session_state.own_props['Value ($)'].isna().sum())
                html(f'<p class="small">Found these on {where_from}, which shows where each home is but not '
                     f"what it's worth. {st.session_state.get('value_note', '')} The Source column says where "
                     'each value came from; edit any value in the table.</p>')
                if blanks:   # only when the automatic values couldn't cover every home
                    html(f'<p class="small">{blanks} home{"s" if blanks != 1 else ""} still '
                         f'{"have" if blanks != 1 else "has"} no value. Type them in, or fill them all with one '
                         'typical price:</p>')
                    c, d = st.columns([2, 1])
                    st.session_state.setdefault('typical-value', 1_500_000)
                    typical = c.number_input('Typical home value ($)', 0, 100_000_000, step=50_000,
                                             key='typical-value', label_visibility='collapsed')
                    if d.button('Fill blank values', key='fill-values', width='stretch'):
                        table = st.session_state.own_props.copy()
                        table['Value ($)'] = table['Value ($)'].fillna(typical)
                        st.session_state.own_props = table
                        st.rerun()
                paste_values()
            else:
                html('<p class="small">Values are <b>assessed values</b>, which under Proposition 13 rise at most 2% '
                     'a year from the purchase price, so long-owned homes show far less than they\'d sell for. '
                     'That makes losses look smaller (and makes the property tax figures exact). Edit any value '
                     'in the table if you have a market estimate. Distances are from the center of each parcel.</p>')


def what_if_list(sens):
    """The sensitivity table as a short list: which tests keep the answer and which flip it."""
    rows = []
    for _, row in sens.iloc[1:].iterrows():   # row 0 is the base case
        if row['Answer flips?'] == 'YES':
            rows.append(f'<li class="flip"><b>✕ {row["Test"]}</b><span>answer becomes {"wait" if row["Cheapest"] == "Do nothing" else row["Cheapest"].lower()}</span></li>')
        else:
            rows.append(f'<li class="hold"><b>✓ {row["Test"]}</b><span>same answer</span></li>')
    return f'<ul class="whatifs">{"".join(rows)}</ul>'


def year_text(year):
    """A year for display: 'Now' for this year or earlier, 'After 2100' past the end of the comparison."""
    if year is None:
        return '-'
    if year <= engine.BASE_YEAR:
        return 'Now'
    if year > engine.END_YEAR:
        return 'After 2100'
    return str(year)


def phased_plan_text(phased):
    """The phased plan in one plain sentence: how many sand refills, from when, then what."""
    n, every, switch = phased['refills'], phased['every'], phased['switch_year']
    then = phased['then'].lower().replace('do nothing', 'let erosion continue')
    if n <= 1:   # the switch comes before a second refill would be due
        return f'Add sand once now ({engine.BASE_YEAR}), which holds the shoreline until {switch}, then {then}.'
    last = engine.BASE_YEAR + (n - 1) * every
    return (f'Add sand {n} times, every {every} years from now ({engine.BASE_YEAR} to {last}), '
            f'which holds the shoreline until {switch}, then {then}.')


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
    if t['first_loss'] <= engine.END_YEAR:
        steps.append((t['first_loss'], 'First building or street reached if nothing is done', ''))
    else:
        steps.append(('2100', 'No building or street reached before 2100',
                      'At these erosion rates. Keep measuring: a faster rate brings this date forward.'))
    steps = [x for x in steps if int(x[0]) <= engine.END_YEAR]
    steps.sort(key=lambda x: int(x[0]))
    items = ''.join(f'<li><span class="yr">{y}</span><div><b>{title}</b><p class="small">{text}</p></div></li>'
                    for y, title, text in steps)
    html(f'<ol class="timeline">{items}</ol>')
    html(f"""<div class="trigger"><div class="eyebrow">Warning sign to watch for</div>
    <p>Don't just wait for the date. Act when the cliff edge or shoreline gets within about
    <b>{t['distance_trigger_ft']} ft</b> of the first building. That's {s['retreat_lead_years']} years of erosion
    at {t['rate_ft_per_year']} ft per year, the time needed to plan and carry out {best.lower()}.</p></div>""")

    phased = cached_pathway(props, s)
    single = result['totals'][best]
    if single > 0:
        gap = phased['total'] / single - 1
        verdict = (f"That's <b>{-gap:.0%} cheaper</b> than {best.lower()} on its own." if gap < 0 else
                   f"That's {gap:.0%} more than {best.lower()} on its own, so starting with sand doesn't pay off here.")
    else:
        verdict = ''
    plan = phased_plan_text(phased)
    html(f"""<div class="phased"><div class="eyebrow">Phased option</div>
    <p><b>{plan}</b> About {money(phased['refill_cost'])} per refill. Total {money(phased['total'])} in today's
    dollars. {verdict}</p>
    <p class="small">The tool tried switching every 5 years from {engine.BASE_YEAR + 5} to 2095, to every option,
    and this was the cheapest phased plan.</p></div>""")


@st.cache_data(persist='disk', show_spinner=False)
def find_on_map(names, city):
    import geo
    return geo.geocode_many(list(names), city)


def home_coords(props, s):
    """{name: (lon, lat)} for every home: saved coordinates first, then the address lookup (cached).
    Returns None if the area has no city to look addresses up in."""
    coords = {r['Name']: (r['Lon'], r['Lat']) for _, r in props.iterrows()
              if 'Lat' in props and pd.notna(r.get('Lat'))}
    missing = [n for n in props['Name'] if n not in coords]
    if missing:
        city = s.get('city')
        if not isinstance(city, str) or not city:
            return None
        with st.spinner('Finding the homes on the map (first time only)...'):
            coords.update({k: v for k, v in find_on_map(tuple(missing), city).items() if v})
    return coords


@st.cache_resource(show_spinner=False)
def cosmos_data():
    import cosmos
    return cosmos.load(os.path.join(HERE, 'cosmos'))


@st.cache_data(show_spinner=False)
def cosmos_rates(points, slr_cm):
    """Projected erosion rate (ft/yr) at each (name, lon, lat), or None where the model has no answer."""
    import cosmos
    data = cosmos_data()
    return {name: cosmos.rate_ft_per_year(data, lon, lat, slr_cm) for name, lon, lat in points}


def apply_rate_source(props, s):
    """If a CoSMoS projection is picked, replace each home's erosion rate with the projected one."""
    slr_cm = RATE_SOURCE_CM.get(s.get('rate_source'))
    if not slr_cm:
        return props, s, None
    coords = home_coords(props, s)
    if not coords:
        return props, s, "Couldn't place these homes on the map, so measured rates are used."
    with st.spinner('Reading the USGS sea-level rise projections...'):
        rates = cosmos_rates(tuple((n, *coords[n]) for n in props['Name'] if n in coords), slr_cm)
    props = props.copy()
    props[engine.RATE_COLUMN] = [rates.get(n) for n in props['Name']]
    found = [r for r in rates.values() if r is not None and r > 0]
    if not found:
        return props, s, 'The projections show no erosion here, so measured rates are used for the area.'
    s = {**s, 'erosion_rate': sorted(found)[len(found) // 2]}   # median: used for the street and blanks
    note = (f"Using USGS CoSMoS-COAST projections ({slr_cm / 100:g} m of sea-level rise by 2100): "
            f"erosion of about {s['erosion_rate']:.1f} ft/yr here (median).")
    return props, s, note


@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False, max_entries=200)
def county_parcels(street, town):
    """Los Angeles County parcels on a street, remembered for a week so a repeat search is instant."""
    import parcels
    return parcels.homes_on_street(street, town)


@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False, max_entries=200)
def state_parcels(street, town, county):
    """Statewide parcel-map results for a street, remembered for a week (a failed search isn't)."""
    import parcels
    return parcels.homes_statewide(street, town, county)


MAX_BOX_DEG = 0.05   # about 5 km: bigger stretches are too much to ask OpenStreetMap for every time


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def osm_buildings(south, west, north, east):
    """OpenStreetMap buildings in a box, remembered for a day, or None if the stretch is too big or the
    servers are busy (also remembered, so a busy server doesn't slow down every slider move)."""
    import buildings
    if north - south > MAX_BOX_DEG or east - west > MAX_BOX_DEG:
        return None
    try:
        return buildings.fetch(south, west, north, east, servers=2, wait=15)
    except Exception:
        return None


def whole_coast(props, s):
    """Every building in this stretch that erosion reaches by 2100 (OpenStreetMap), or None."""
    import buildings
    coords = home_coords(props, s)
    if not coords:
        return None
    try:
        def fetcher(*box):
            found = osm_buildings(*(round(x, 4) for x in box))
            if found is None:
                raise RuntimeError('no OpenStreetMap buildings for this stretch')
            return found
        with st.spinner('Counting every building along this stretch of coast...'):
            return buildings.reached_by_2100(props, s, coords, shorelines(), fetcher=fetcher)
    except Exception:
        return None


def map_tab(props, s):
    import mapview
    coords = home_coords(props, s)
    if coords is None:
        st.info('Add the city and state to place these homes on the map.')
        return
    deck, old_year = mapview.build(props, s, coords, shorelines(), others=whole_coast(props, s))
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
    html('<p class="small"><b>Filled dots</b> are the homes listed for this area, with their values. '
         '<b>Small outlined dots</b> are the other buildings along this stretch that erosion reaches by 2100 '
         '(from OpenStreetMap). Projected shorelines move the 2016 line inland at the current erosion speed; '
         'homes measured to a cliff edge can be reached before the shoreline arrives.</p>')


def affected_tab(props, s):
    """Who loses what under each option: homes, the public beach, and the tax base."""
    import buildings
    table, totals = engine.who_is_affected(props, s)
    found = whole_coast(props, s)
    households, tax = totals['households'], totals['tax']
    if found is not None and len(found):
        households, others, unknown_apts = buildings.household_count(found, totals['households'])
        typical = props['Value ($)'].median()
        tax = totals['tax'] + others * typical * engine.PROPERTY_TAX_RATE
        coast_note = (f"That's the {totals['households']:,.0f} listed households plus <b>{others}</b> other "
                      f"buildings along this stretch found in OpenStreetMap"
                      + (f" ({unknown_apts} apartment buildings counted as one household each, so this is low)"
                         if unknown_apts else '') + '.')
        tax_note = ' Includes an estimate for the other buildings, at the typical listed home value.'
    elif found is not None:
        coast_note = 'OpenStreetMap shows no other buildings reached by 2100 along this stretch.'
        tax_note = ''
    else:
        coast_note = ("Only the listed homes are counted (OpenStreetMap was busy, or this stretch is too long "
                      "to count every building).")
        tax_note = ''
    if households != totals['households']:   # show the whole-coast numbers in the table too
        for option in ('Do nothing', 'Managed retreat'):
            table.loc[table['Option'] == option, 'Households displaced by 2100'] = households
            table.loc[table['Option'] == option, 'Property tax base lost ($/yr)'] = tax
    city_share = tax * engine.CITY_SHARE_OF_BASE_TAX
    renters = (f"{totals['in_apartments']:,.0f} listed households live in apartment buildings, so most are renters. "
               if totals['in_apartments'] else '')
    html(f"""<div class="impact">
      <div><h4>Households</h4><p>About <b>{households:,.0f}</b> lose their homes by 2100 if nothing is
        done. {renters}{coast_note}</p></div>
      <div><h4>Property tax</h4><p>Up to <b>{money(tax)} a year</b> stops coming in once those homes
        are gone. The city's own share is roughly <b>{money(city_share)} a year</b>; the rest goes to the county,
        schools and special districts.{tax_note}</p></div>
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
@st.cache_data(show_spinner=False, max_entries=200)
def cached_results(props, s):
    """The answer, losses by decade and what-if tests (remembered, so moving back to a setting is instant)."""
    return engine.run_scenario(props, s), engine.at_risk_by_decade(props, s), engine.sensitivity(props, s)


@st.cache_data(show_spinner=False, max_entries=200)
def cached_pathway(props, s):
    return engine.best_pathway(props, s)


CLOSE_CALL = 0.10   # the two cheapest options within 10% of each other


def already_note(props, s):
    """Explains homes the measured erosion should already have reached, or '' if there are none."""
    n = engine.already_reached(props, s)
    if not n:
        return ''
    return (f'<p class="small holds close-call">⚠ At {n} home{"s" if n != 1 else ""}, the measured erosion '
            f'rate says the coast should already have reached {"them" if n != 1 else "it"}, so the tool counts '
            f'{"them" if n != 1 else "it"} as at risk now. If a seawall or rocks are holding the coast back there, '
            'set “Year erosion reaches assets” to the year that protection is expected to fail.</p>')


def close_call_note(totals):
    """A plain warning when the two cheapest options cost almost the same, or '' if they don't."""
    (first, low), (second, high) = sorted(totals.items(), key=lambda kv: kv[1])[:2]
    if low <= 0 or high / low - 1 > CLOSE_CALL:
        return ''
    label = lambda option: 'waiting' if option == 'Do nothing' else option.lower()
    note = f"{label(first).capitalize()} and {label(second)} are within {high / low - 1:.0%} of each other here, so this is a close call."
    if 'Do nothing' in (first, second):
        note += (" Costs the tool doesn't count, like emergency demolitions when a bluff fails suddenly and "
                 "displaced residents, would favor acting earlier.")
    else:
        note += ' Small changes in costs could flip the answer; see the what-if tests.'
    return f'<p class="small holds close-call">⚖ {note}</p>'


def tool():
    html('<div class="page-tool"></div>')
    if not st.session_state.get('demo_offered'):
        st.session_state.demo_offered = True
        demo_offer()
        st.stop()   # draw only the welcome box, so its buttons respond right away; the tool loads after

    top = st.columns([1, 3.2, 1.3, 1.3])
    top[0].button('← Home', on_click=go, args=('home',))
    top[1].markdown('<div class="tool-title">California Coastal Erosion Decision Tool</div>', unsafe_allow_html=True)
    top[2].button('Methods', on_click=go, args=('methods',), width='stretch')
    top[3].button('▶ Watch demo', on_click=start_demo, width='stretch')

    area = area_tabs()
    if is_own(area):
        if st.query_params.get('area') != OWN:
            st.query_params.from_dict({'page': 'tool', 'area': OWN})
        loaded = own_area()
        if loaded is None:
            return
        name, props, base = loaded
    else:
        name, props, base = engine.load_area(os.path.join(AREAS, EXAMPLES[area]))

    left, right = st.columns([1, 2.3], gap='large')
    with left:
        s = assumption_panel(base, area)
        props, s, rate_note = apply_rate_source(props, s)
        if rate_note:
            html(f'<p class="small share">📈 {rate_note}</p>')
        save_to_link(area)
        if not is_own(area):
            html('<p class="small share">🔗 The page address now saves this area and your slider settings. '
                 'Copy it from the address bar to share this exact scenario.</p>')
    result, at_risk, sens = cached_results(props, s)
    tests = len(sens) - 1
    flips = int((sens['Answer flips?'] == 'YES').sum())

    with right:
        if st.session_state.get('demo_step'):
            demo_banner(demo_steps(name, props, result, flips, tests))
        if result['act_now']:
            third = f"<div><b>{money(result['savings'])}</b><span>saved vs. waiting</span></div>"
        elif result['totals']['Do nothing'] > 0:
            gap = result['totals'][result['best_action']] / result['totals']['Do nothing'] - 1
            third = f"<div><b>+{gap:.0%}</b><span>{result['best_action'].lower()} costs more than waiting</span></div>"
        else:
            third = f"<div><b>{money(result['totals'][result['best_action']])}</b><span>cost of {result['best_action'].lower()}</span></div>"
        low, high = engine.saving_range(sens)
        range_text = (f"Saving from {result['best_action'].lower()} vs. waiting, across the what-if tests: "
                      f"<b>{signed(low)} to {signed(high)}</b> (below zero means waiting is cheaper).")
        on_cliffs = engine.CLIFF_COLUMN in props and props[engine.CLIFF_COLUMN].notna().any()
        cliff_note = ('<p class="small holds">Loss years are estimates: tested on 8 real cliff-top losses, '
                      'they were typically off by about 12 years either way.</p>') if on_cliffs else ''
        if 'Armoring' in props and props['Armoring'].notna().any():
            cliff_note += ('<p class="small holds">⚠ This counts slow, long-term erosion only, not storm waves or '
                           'flooding. Homes right behind a damaged or failing wall can be hit by storms long before '
                           'erosion reaches them, so check the wall\'s condition before trusting a “wait”.</p>')
        with st.container(key='result'):
            html(f"""<div class="eyebrow">{name}</div><h2>{result['headline']}</h2>
            <p class="lead">{result['detail']}</p>
            <div class="stats"><div><b>{year_text(result['plan_by'])}</b><span>start planning by</span></div>
            <div><b>{year_text(result['first_loss'])}</b><span>first loss if waiting</span></div>{third}</div>
            <p class="small holds">{range_text}</p>{cliff_note}
            <p class="small holds">Same answer in {tests - flips} of {tests} what-if tests, each changing one
            assumption.</p>{close_call_note(result['totals'])}{already_note(props, s)}""")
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
        extra = (f"<p><b>Saving range across what-if tests:</b> {signed(low)} to {signed(high)}.</p>"
                 + report_plan_html(props, s, result))
        st.download_button('📄 Download a report of this answer',
                           report.build_report(name, result, at_risk, sens, 'Custom', extra_html=extra),
                           f"{name} report.html", mime='text/html',
                           help='Opens in any browser. Use File → Print → Save as PDF for a PDF.')
    footer()


def report_plan_html(props, s, result):
    """Plan, warning sign and who's affected, as plain HTML for the downloadable report."""
    t = engine.triggers(props, s, result)
    _, who = engine.who_is_affected(props, s)
    phased = cached_pathway(props, s)
    act = f"acting becomes cheaper than waiting in {t['act_by']}; " if t['act_by'] else ''
    return (f"<h2>Plan and warning sign</h2><p>Start monitoring now; start planning by "
            f"{year_text(t['plan_by']).lower()}; {act}first loss if nothing is done: {year_text(t['first_loss']).lower()}. "
            f"Act when the cliff edge or shoreline is within about {t['distance_trigger_ft']} ft of the first building.</p>"
            f"<p>Best phased plan: {phased_plan_text(phased)} Total {money(phased['total'])} in today's dollars.</p>"
            f"<h2>Who's affected</h2><p>{who['households']:,.0f} households lose their homes by 2100 if nothing is "
            f"done ({who['in_apartments']:,.0f} in apartment buildings). Up to {money(who['tax'])} a year of property "
            f"tax base lost (city share roughly {money(who['tax'] * engine.CITY_SHARE_OF_BASE_TAX)}). A wall would "
            f"remove the public beach by {who['beach_gone']}.</p>")


# ---------- Route to the current page ----------
load_style()
load_shared_link()
page = st.session_state.get('page', 'home')
# Each page is drawn inside one slot that's replaced as a whole, so the old page disappears at once
# instead of lingering faded on screen while the new one loads.
with st.empty().container(key=f'page-{page}'):
    if page == 'tool':
        tool()
    elif page == 'methods':
        if st.query_params.get('page') != 'methods':
            st.query_params.from_dict({'page': 'methods'})
        methods()
    else:
        if st.query_params:
            st.query_params.clear()
        home()
