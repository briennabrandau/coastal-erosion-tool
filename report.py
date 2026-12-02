"""Charts and a shareable one-page report for one area.

The app shows the same charts on screen; build_report() packs them, with the tables,
into a single HTML file that opens in any browser and prints to PDF.
"""
import base64
import io
from datetime import date

import matplotlib
matplotlib.use('Agg')   # draw charts without a screen
import matplotlib.pyplot as plt

from engine import OPTIONS

# One fixed color per option, so an option looks the same in every chart
COLORS = dict(zip(OPTIONS, ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac']))
TEXT, MUTED, GRID = '#191919', '#666666', '#e5e5e5'
# Dark version for the web app: same hues, steps that read on a dark background
DARK_COLORS = dict(zip(OPTIONS, ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b']))
DARK_INK = ('#e4edf6', '#8199b0', '#17304a')   # text, muted, grid


def _ink(dark):
    """(series colors, text, muted, grid) for a light or dark background."""
    return (DARK_COLORS, *DARK_INK) if dark else (COLORS, TEXT, MUTED, GRID)


def _style(ax, dark=False):
    _, _, muted, grid = _ink(dark)
    for side in ['top', 'right', 'left']:
        ax.spines[side].set_visible(False)
    ax.spines['bottom'].set_color(muted)
    ax.tick_params(colors=muted, length=0)
    ax.grid(axis='y', color=grid, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_facecolor('none')


def cost_chart(result, small=False, dark=False):
    """Running total of each option's cost in today's dollars, 2026 -> 2100.
    small=True draws a compact version (no legend); dark=True for a dark background."""
    colors, TEXT, MUTED, _ = _ink(dark)
    cumulative = result['cumulative'] / 1e6
    fig, ax = plt.subplots(figsize=(5.2, 2.8) if small else (8, 4.2), dpi=150)
    fig.patch.set_alpha(0)
    _style(ax, dark)
    for option in OPTIONS:
        ax.plot(cumulative.index, cumulative[option], color=colors[option], linewidth=2, label=option)
    # End-of-line labels, nudged apart so close totals don't print on top of each other
    ends = cumulative.iloc[-1].sort_values()
    min_gap = (ends.max() - min(ends.min(), 0)) * 0.06 or 1
    label_y = []
    for value in ends:
        label_y.append(max(value, label_y[-1] + min_gap) if label_y else value)
    for (option, value), y in zip(ends.items(), label_y):
        ax.annotate(f"{option}  ${value:,.0f}M", (cumulative.index[-1], value), xytext=(8, y),
                    textcoords=('offset points', 'data'), va='center', fontsize=7 if small else 8,
                    color=TEXT)
    if result['tipping']:
        ax.axvline(result['tipping'], color=MUTED, linestyle=':', linewidth=1)
        ax.text(result['tipping'], ax.get_ylim()[0], f" acting cheaper from {result['tipping']}",
                fontsize=7 if small else 8, color=MUTED, va='bottom')
    ax.set_ylabel("Total cost so far ($M, today's dollars)", color=MUTED, fontsize=7 if small else 9)
    if not small:
        ax.legend(frameon=False, fontsize=8, loc='upper left', labelcolor=TEXT)
    ax.set_xlim(cumulative.index[0], cumulative.index[-1])
    ax.tick_params(labelsize=7 if small else 9)
    fig.subplots_adjust(right=0.66 if small else 0.72)
    return fig


def losses_chart(at_risk, dark=False):
    """Value lost in each decade if nothing is done."""
    colors, TEXT, MUTED, _ = _ink(dark)
    by_decade = at_risk.groupby('Decade')['Value ($)'].sum() / 1e6
    fig, ax = plt.subplots(figsize=(8, 3), dpi=150)
    fig.patch.set_alpha(0)
    _style(ax, dark)
    ax.bar(by_decade.index, by_decade.values, color=colors['Do nothing'], width=0.6)
    for x, v in zip(by_decade.index, by_decade.values):
        ax.text(x, v, f"${v:,.1f}M", ha='center', va='bottom', fontsize=8, color=TEXT)
    ax.set_ylabel("Value lost ($M, not discounted)", color=MUTED, fontsize=9)
    fig.tight_layout()
    return fig


def _png(fig):
    buffer = io.BytesIO()
    fig.savefig(buffer, format='png', bbox_inches='tight')
    plt.close(fig)
    return base64.b64encode(buffer.getvalue()).decode()


def _table(df, money=()):
    df = df.copy()
    for column in money:
        df[column] = df[column].map(lambda v: f"${v:,.0f}")
    return df.to_html(index=False, border=0, classes='t')


def build_report(name, result, at_risk, sens, scenario_name, extra_html=''):
    totals = result['totals'].rename('Total cost ($)').rename_axis('Option').reset_index()
    risk = at_risk[['Name', 'Value ($)', 'Distance (ft)', 'Erosion rate (ft/yr)', 'Year lost']].copy()
    risk['Erosion rate (ft/yr)'] = risk['Erosion rate (ft/yr)'].round(2)
    return f"""<!doctype html><html><head><meta charset="utf-8">
<title>{name} coastal report</title>
<style>
 body{{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:{TEXT};max-width:820px;margin:32px auto;padding:0 16px;line-height:1.45}}
 h1{{margin-bottom:0}} .sub{{color:{MUTED};margin-top:4px}}
 .card{{border:1px solid {GRID};border-radius:10px;padding:16px 20px;margin:20px 0}}
 .card b{{font-size:1.4em}} img{{width:100%}}
 table.t{{border-collapse:collapse;width:100%;font-size:13px}}
 table.t th,table.t td{{text-align:left;padding:5px 8px;border-bottom:1px solid {GRID}}}
 .note{{color:{MUTED};font-size:13px}}
</style></head><body>
<h1>{name}</h1>
<p class="sub">Coastal erosion decision report · {scenario_name} sea-level scenario · {date.today():%B %d, %Y}</p>
<div class="card"><b>{result['headline']}</b><br>{result['detail']}</div>
{extra_html}

<h2>Cost of each option over time</h2>
<img src="data:image/png;base64,{_png(cost_chart(result))}">
{_table(totals, money=['Total cost ($)'])}

<h2>What's lost if nothing is done</h2>
<img src="data:image/png;base64,{_png(losses_chart(at_risk))}">
{_table(risk, money=['Value ($)'])}

<h2>Would a different assumption change the answer?</h2>
{_table(sens, money=['Cost ($)'])}

<h2>How to read this</h2>
<p class="note">All costs are in today's dollars (future costs discounted at 3% a year) and run
through 2100. "Do nothing" counts homes, streets and pipes lost as erosion reaches them;
armor options count building, rebuilding every 20 years and the beach lost in front of the wall;
managed retreat counts buying homes out 10 years before erosion arrives.
Erosion rates come from USGS shorelines (1998/2002 to 2016). In a 1998-to-2016 backtest
at Esplanade, Pacifica, the coast moved about twice as far as the long-term historical rate predicted,
so treat dates as estimates and check the "Erosion 2x faster" row above.
Distances are measured to the shoreline, not the cliff edge, so on bluffs homes may be at risk sooner.</p>
<p class="note">Sources: USGS California shorelines 1998–2016 (doi:10.5066/P91QSGXF); City of Pacifica
Sea-Level Rise Vulnerability Assessment and Adaptation Plan (ESA, 2018); property values per the area spreadsheet.</p>
</body></html>"""
