"""Web app: pick or upload a stretch of coast, see which option is cheapest and when to act.

Run it with:  streamlit run app.py
"""
import io
import os

import pandas as pd
import streamlit as st

import engine
import report
from validate import check_area

HERE = os.path.dirname(os.path.abspath(__file__))
AREAS = os.path.join(HERE, 'areas')
SHORELINES = os.path.join(HERE, 'shorelines')
TEMPLATE = os.path.join(AREAS, 'BLANK_Area_Template.xlsx')
EXAMPLES = {
    'Esplanade, Pacifica': 'Esplanade_inputs.xlsx',
    'Beach Blvd, Pacifica': 'Beach_Blvd_inputs.xlsx',
    'Broad Beach, Malibu': 'Broad_Beach_inputs.xlsx',
}

st.set_page_config(page_title='Coastal Erosion Decision Tool', page_icon='🌊', layout='wide')


@st.cache_resource(show_spinner='Loading USGS shorelines (first time only)...')
def shorelines():
    import geo   # only needed for measuring, so loaded only when used
    return geo.load_shorelines(SHORELINES)


def replace_properties(file_bytes, props):
    """Return a copy of the spreadsheet with its Properties sheet replaced."""
    sheets = pd.read_excel(io.BytesIO(file_bytes), sheet_name=None)
    sheets['Properties'] = props
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine='openpyxl') as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name, index=False)
    return out.getvalue()


# ---------- Sidebar: choose the area and the scenario ----------
with st.sidebar:
    st.header('1. Choose a stretch of coast')
    choice = st.radio('Area', list(EXAMPLES) + ['Upload my own'], label_visibility='collapsed')
    if choice == 'Upload my own':
        with open(TEMPLATE, 'rb') as f:
            st.download_button('Download the blank template', f, 'BLANK_Area_Template.xlsx')
        uploaded = st.file_uploader('Upload your filled-in template', type='xlsx')
        if uploaded is None:
            st.info('Fill in the template, then upload it here.')
            st.stop()
        file_key, file_bytes = uploaded.name, uploaded.getvalue()
    else:
        file_key = EXAMPLES[choice]
        with open(os.path.join(AREAS, file_key), 'rb') as f:
            file_bytes = f.read()

    st.header('2. Sea-level scenario')
    scenario_name = st.radio('Scenario', list(engine.SCENARIO_FACTORS), horizontal=True,
                             label_visibility='collapsed',
                             help='Low: erosion continues at measured rates. High: 1.5x faster.')

# Distances filled in by the address lookup replace the uploaded file for this session
if st.session_state.get('filled_for') == file_key:
    file_bytes = st.session_state['filled_bytes']

st.title('🌊 Coastal Erosion Decision Tool')
st.caption('Compares waiting, rock revetment, concrete seawall and managed retreat '
           "through 2100, in today's dollars.")

# ---------- Check the spreadsheet ----------
problems, warnings = check_area(io.BytesIO(file_bytes))
blank_distances = [p for p in problems if 'Distance (ft) is blank' in p]
other_problems = [p for p in problems if p not in blank_distances]

if other_problems:
    st.error('**Fix these in the spreadsheet, then upload it again:**\n\n- ' + '\n- '.join(other_problems))
    st.stop()

if blank_distances:
    st.warning(f"{len(blank_distances)} home(s) have no distance yet. The tool can look up each "
               "address and measure it against the USGS shorelines.")
    city = st.text_input('City and state for the addresses', placeholder='Pacifica, CA')
    if st.button('Fill in distances', type='primary', disabled=not city):
        import geo
        _, props, _ = engine.load_area(io.BytesIO(file_bytes))
        bar = st.progress(0.0)
        props, _, not_found = geo.auto_measure(props, city, shorelines(),
                                               progress=lambda f, text: bar.progress(f, text))
        bar.empty()
        st.session_state['filled_for'] = file_key
        st.session_state['filled_bytes'] = replace_properties(file_bytes, props)
        if not_found:
            st.session_state['not_found'] = not_found
        st.rerun()
    st.stop()

if st.session_state.get('filled_for') == file_key:
    st.success('Distances filled in from the addresses. Download the updated spreadsheet to keep them.')
    st.download_button('Download updated spreadsheet', file_bytes, f"measured_{file_key}")
    if st.session_state.get('not_found'):
        st.warning("Couldn't find: " + ', '.join(st.session_state['not_found']) +
                   '. Measure these in Google Earth and add them to the spreadsheet.')

if warnings:
    with st.expander(f'⚠️ {len(warnings)} value(s) look unusual. Worth a second look'):
        for w in warnings:
            st.write('- ' + w)

# ---------- Run the engine ----------
name, props, settings = engine.load_area(io.BytesIO(file_bytes))
s = {**settings, **engine.scenario(scenario_name)}
result = engine.run_scenario(props, s)
at_risk = engine.at_risk_by_decade(props, s)
sens = engine.sensitivity(props, s)

st.header(name)
left, right = st.columns([2, 1])
with left:
    st.subheader(f"Recommendation: {result['headline']}")
    st.write(result['detail'])
with right:
    st.metric('Start planning by', result['plan_by'])
    st.metric('First loss if nothing is done', result['first_loss'])

st.subheader('Cost of each option over time')
st.pyplot(report.cost_chart(result))
totals = result['totals'].rename("Total cost ($, today's dollars)").rename_axis('Option').reset_index()
st.dataframe(totals, hide_index=True, column_config={
    "Total cost ($, today's dollars)": st.column_config.NumberColumn(format='$%,.0f')})

st.subheader("What's lost if nothing is done")
if at_risk.empty:
    st.write('Nothing is reached by erosion before 2100 in this scenario.')
else:
    st.pyplot(report.losses_chart(at_risk))
    st.dataframe(at_risk.drop(columns='Decade'), hide_index=True, column_config={
        'Value ($)': st.column_config.NumberColumn(format='$%,.0f'),
        'Erosion rate (ft/yr)': st.column_config.NumberColumn(format='%.2f')})

st.subheader('Would a different assumption change the answer?')
st.caption('Each row reruns the whole model with one assumption changed. '
           '"YES" means the cheapest option changes, so that assumption matters most.')
st.dataframe(sens, hide_index=True, column_config={
    'Cost ($)': st.column_config.NumberColumn(format='$%,.0f')})

st.divider()
html = report.build_report(name, result, at_risk, sens, scenario_name)
st.download_button('📄 Download the report', html, f"{name} report.html", mime='text/html',
                   type='primary', help='Opens in any browser. Use Print → Save as PDF for a PDF.')

with st.expander('How the tool works and its limits'):
    with open(os.path.join(HERE, 'README.md')) as f:
        st.markdown(f.read())
