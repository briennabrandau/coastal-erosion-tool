"""End-to-end check of "Find homes" on real streets, with the real data services (run by GitHub Actions).

Drives the app like a person would (Streamlit's AppTest), then checks the results make sense:
homes found, a real coast length, every value filled, sensible cliff distances and walls, and an
answer card with no 'nan', 'inf' or impossible years. Usage:
  python tools/qa_live.py "Cliff Dr|Capitola|Santa Cruz" "Broad Beach Rd|Malibu|Los Angeles" ...
"""
import os
import re
import sys
import time

from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app.py')
BAD = [r'\bnan\b', r'\binf\b', r'NaN', r'None%', r'\b(?:2[2-9]\d\d|[3-9]\d\d\d)\b']
failures = []


def plain(text):
    return ' '.join(re.sub(r'<[^>]+>', ' ', text).split())


at = AppTest.from_file(APP, default_timeout=600)
at.query_params['page'] = 'tool'
at.run()
for spec in sys.argv[1:]:
    street, city, county = spec.split('|')
    start = time.time()
    at.segmented_control[0].set_value('＋ New area').run()
    at.text_input(key='county-street').input(street)
    at.text_input(key='county-city').input(city)
    at.text_input(key='county-name').input(county).run()
    [b for b in at.button if b.key == 'county-go'][0].click().run()
    took = time.time() - start
    props = at.session_state['own_props'] if 'own_props' in at.session_state else None
    length = at.session_state['own-length'] if 'own-length' in at.session_state else None
    print(f'\n=== {street}, {city} ({county}) — {took:.0f}s')
    for e in at.exception:
        failures.append(f'{street}: EXCEPTION {e.value[:300]}')
        print('  EXCEPTION', e.value, '\n   ', '\n    '.join(e.stack_trace[-12:]))
    for m in list(at.success) + list(at.warning) + list(at.error):
        print('  message:', plain(m.value)[:600])
    if props is None or props.empty:
        failures.append(f'{street}: no homes found')
        continue
    log = at.session_state['finder_log'] if 'finder_log' in at.session_state else []
    slow = [(round(b[0] - a[0], 1), a[1][:70]) for a, b in zip(log, log[1:]) if b[0] - a[0] > 5]
    print('  slow steps:', slow)
    blanks = int(props['Value ($)'].isna().sum())
    cliffs = int(props['Distance to cliff edge (ft)'].notna().sum())
    walls = int(props['Armoring'].notna().sum()) if 'Armoring' in props else 0
    print(f'  homes {len(props)}, coast length {length} ft, blank values {blanks}, on a bluff {cliffs}, '
          f'walls in front {walls}, starts {at.session_state["own-starts"] if "own-starts" in at.session_state else "?"}')
    print('  values: min ${:,.0f}, median ${:,.0f}, max ${:,.0f}'.format(
        props['Value ($)'].min(), props['Value ($)'].median(), props['Value ($)'].max()))
    print('  sources:', props['Source'].str.split(' \\(').str[0].value_counts().to_dict())
    if length is None or length < 50 or length > 100_000:
        failures.append(f'{street}: coast length {length}')
    if blanks:
        failures.append(f'{street}: {blanks} homes without a value')
    if (props['Value ($)'] <= 0).any():
        failures.append(f'{street}: zero or negative values')
    cliff = props['Distance to cliff edge (ft)'].dropna()
    if (cliff < 0).any() or (cliff > props.loc[cliff.index, 'Distance (ft)'] + 1).any():
        failures.append(f'{street}: a cliff edge farther than the water')
    card = [m.value for m in at.markdown if 'class="eyebrow"' in m.value and '<h2>' in m.value]
    if not card:
        failures.append(f'{street}: no answer card')
        continue
    text = plain(card[0])
    print('  card:', text[:420])
    for bad in BAD:
        if re.search(bad, text):
            failures.append(f'{street}: card has {bad}: {text[:200]}')
    for m in at.markdown:
        t = plain(m.value)
        if 'Phased option' in t or 'Plan' in t[:20]:
            for bad in BAD:
                if re.search(bad, t):
                    failures.append(f'{street}: plan text has {bad}')
    chart_free = [m for m in re.findall(r'(Rock revetment|Concrete seawall)', text)]
print('\nFAILURES:' if failures else '\nALL CHECKS PASSED')
for f in failures:
    print(' -', f)
sys.exit(1 if failures else 0)
