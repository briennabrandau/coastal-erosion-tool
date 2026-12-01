"""Backtest: would an erosion rate known in 1998 have predicted what actually happened by 2016?

The tool's biggest assumption is the erosion rate. This checks it against history:
pretend it is 1998, predict how far the coast will move by 2016 using the rate that was
published back then, and compare with how far the USGS shorelines show it really moved.
"""
import pandas as pd

from engine import RATE_COLUMN


def backtest_rate(props, old_rate, start_year=1998, end_year=2016):
    """Compare predicted vs. actual retreat at each home.

    old_rate: the erosion rate (ft/yr) someone would have used in start_year.
    The actual retreat comes from each home's measured rate (USGS start_year -> end_year).
    """
    years = end_year - start_year
    t = props[['Name', RATE_COLUMN]].dropna().copy()
    t = t[t[RATE_COLUMN] > 0]   # armored spots (zero/negative) can't be tested
    t['Predicted retreat (ft)'] = int(round(old_rate * years))
    t['Actual retreat (ft)'] = (t[RATE_COLUMN] * years).round().astype(int)
    t['Actual / predicted'] = (t['Actual retreat (ft)'] / t['Predicted retreat (ft)']).round(1)
    return t.drop(columns=RATE_COLUMN).reset_index(drop=True)


def summary(table):
    ratio = table['Actual / predicted']
    return (f"{len(table)} homes: the coast moved {ratio.min():.1f}x to {ratio.max():.1f}x "
            f"as far as predicted (median {ratio.median():.1f}x).")


if __name__ == '__main__':
    from engine import load_area
    # Published in 1998-era history: Esplanade bluffs retreated 1.5-2 ft/yr on average
    # over 146 years (Hapke et al., USGS publication 70033640).
    _, props, _ = load_area('areas/Esplanade_inputs.xlsx')
    for rate in (1.5, 2.0):
        table = backtest_rate(props, rate)
        print(f"\nUsing {rate} ft/yr:", summary(table))
    print(backtest_rate(props, 2.0).to_string())
