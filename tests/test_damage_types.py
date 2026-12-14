"""Tests for dashboard/views/damage_types.py (View 2, T2): figure contract, peak labels, table, render() on edge filters.

Run from the project root: python -m pytest tests/test_damage_types.py -q
"""
import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import config
from dashboard.data import Filters, damage_by_year_group, load_tables
from dashboard.views import damage_types as D

ALL_COVID = dict(years=(config.FIRST_YEAR, config.LAST_YEAR), include_covid=True)
SCRIPT = """
import sys
sys.path.insert(0, {root!r})
from dashboard.data import Filters, load_tables
from dashboard.views.damage_types import render
render(load_tables(), Filters(**{kw!r}))
"""


@pytest.fixture(scope="module")
def t():
    return load_tables()


def frame(t, **kw):
    return damage_by_year_group(t, Filters(**kw))


def bars(fig):
    return [tr for tr in fig.data if tr.type == "bar"]


def labels(fig):
    return [tr for tr in fig.data if tr.type == "scatter"]


def synthetic(totals, groups=("Hurricane/Tropical", "Flood")):
    """year -> $B, all of it in the first group; the other groups get zeros (they still count as shown groups)."""
    return pd.DataFrame([(y, g, v * 1e9 if g == groups[0] else 0.0) for y, v in totals.items() for g in groups],
                        columns=["year", "disasterGroup", "damage"])


def test_default_figure(t):
    df = frame(t)
    fig = D.damage_figure(df)
    groups = [g for g in config.GROUP_ORDER if g in set(df.disasterGroup)]
    assert [b.uid for b in bars(fig)] == groups                         # stack order = legend order = GROUP_ORDER
    assert [b.name for b in bars(fig)] == [config.GROUP_LABELS[g] for g in groups]
    assert fig.layout.barmode == "stack" and fig.layout.legend.traceorder == "reversed"   # RTL: baseline rightmost
    for b, g in zip(bars(fig), groups):
        assert set(b.marker.color) == {config.GROUP_COLORS[g]}          # nothing tinted before 2024
        assert (b.marker.line.color, b.marker.line.width) == (config.SURFACE, 1)
        assert b.hovertemplate.endswith("<extra></extra>") and b.legendgroup == g
        assert np.nansum(b.y) == pytest.approx(df[df.disasterGroup == g].damage.sum() / 1e9)
    assert (fig.layout.yaxis.tickprefix, fig.layout.yaxis.ticksuffix) == ("$", "B")
    assert fig.layout.xaxis.showgrid is False and fig.layout.xaxis.dtick == 2 and not fig.layout.annotations
    peaks = labels(fig)                                                 # 2017, 2005, 2012: all hurricanes
    assert [p.x[0] for p in peaks] == [2017, 2005, 2012]
    assert peaks[0].text[0].startswith(f"<b>{config.fmt_money(df[df.year == 2017].damage.sum())}</b><br>")
    assert all(config.GROUP_LABELS["Hurricane/Tropical"] in p.text[0] for p in peaks)
    assert all(p.legendgroup == "Hurricane/Tropical" and p.showlegend is False for p in peaks)


def test_percent_mode_stacks_to_100(t):
    fig = D.damage_figure(frame(t, **ALL_COVID), percent=True)
    stack = np.nansum([np.asarray(b.y, dtype=float) for b in bars(fig)], axis=0)
    assert stack == pytest.approx(np.ones(len(stack)))
    assert not labels(fig) and fig.layout.yaxis.tickformat == ".0%"


def test_incomplete_years_are_tinted_and_noted(t):
    fig = D.damage_figure(frame(t, years=(2020, 2026)))
    for b in bars(fig):
        color = config.GROUP_COLORS[b.uid]
        assert list(b.marker.color) == [D.tint(color) if y >= config.FUNDING_INCOMPLETE_FROM else color for y in b.x]
    assert [a.text for a in fig.layout.annotations] == ["מימון חלקי: 2024-2026"]
    note = dict(zip(bars(fig)[0].x, np.asarray(bars(fig)[0].customdata)[:, 3]))
    assert (note[2023], note[2024], note[2026]) == ("", "<br>מימון חלקי", "<br>שנה חלקית, מימון חלקי")
    assert fig.layout.xaxis.dtick == 1


def test_tint():
    assert D.tint("#257de0") == "#a8cbf3"                               # 40% over white
    assert (D.tint("#257de0", 1), D.tint("#257de0", 0)) == ("#257de0", "#ffffff")


def test_peak_labels_clear_taller_bars_and_each_other():
    quiet = {y: 1.0 for y in range(2000, 2021)}
    # 2005 hugs the taller 2004: its label slides right, off 2004's bar
    p = D.peak_labels(synthetic({y: 1.0 for y in range(2000, 2011)} | {2004: 50, 2005: 30, 2009: 10}))
    assert p.year.tolist() == [2004, 2005, 2009] and p.x[0] == 2004 and p.x[2] == 2009 and p.x[1] > 2005
    # a label on the right edge next to a taller bar has nowhere to go
    p = D.peak_labels(synthetic({y: 1.0 for y in range(2006, 2019)} | {2012: 20, 2017: 80, 2018: 9}))
    assert p.year.tolist() == [2017, 2012]
    # two near-equal neighbours: the second label would cover the first
    p = D.peak_labels(synthetic(quiet | {2010: 50, 2011: 49, 2016: 5}))
    assert p.year.tolist() == [2010, 2016] and p.disasterGroup.eq("Hurricane/Tropical").all()


def test_peak_labels_text_and_empty():
    one = D.peak_labels(synthetic({2000: 1, 2001: 5, 2002: 2}, groups=("Fire",)))
    assert one.year.tolist() == [2001, 2002, 2000] and one.text[0] == "<b>$5.0B</b>"   # legend names the only group
    two = D.peak_labels(synthetic({2000: 1, 2001: 5}))
    assert two.text[0] == f"<b>$5.0B</b><br><span style='color:{config.INK_2}'>הוריקן וסערה טרופית</span>"
    assert D.peak_labels(synthetic({2000: 0, 2001: 0})).empty


def test_damage_table(t):
    df = frame(t, years=(2020, 2026))
    money = D.damage_table(df)
    groups = [config.GROUP_LABELS[g] for g in config.GROUP_ORDER if g in set(df.disasterGroup)]
    assert list(money.columns) == groups + [D.TOTAL_COL] and money.index.name == "שנה"
    assert money[groups].sum(axis=1).tolist() == pytest.approx(money[D.TOTAL_COL].tolist())
    assert list(money.index[[0, -2, -1]]) == ["2020", "2025 (מימון חלקי)", "2026 (שנה חלקית, מימון חלקי)"]
    share = D.damage_table(df, percent=True)
    assert share[groups].sum(axis=1).tolist() == pytest.approx([1] * len(share))


@pytest.mark.parametrize("kw, charts", [
    ({}, 1),
    (ALL_COVID, 1),
    (dict(groups=("Flood",)), 1),
    (dict(years=(2024, 2026)), 1),
    (dict(years=(1960, 1980)), 0),      # before the money years
    (dict(decl_types=("FM",)), 0),      # FM has no PA money
    (dict(groups=()), 0),               # nothing selected
])
def test_render(kw, charts):
    at = AppTest.from_string(SCRIPT.format(root=str(config.ROOT), kw=kw)).run(timeout=180)
    assert not at.exception
    assert (len(at.get("plotly_chart")), len(at.info), len(at.dataframe)) == (charts, 1 - charts, charts)
    assert at.header[0].value == "אילו סוגי אסון אחראים לקפיצות בנזק?"
    if not charts:
        return
    years = kw.get("years", config.DEFAULT_YEARS)
    notes = " ".join(c.value for c in at.caption)
    assert ("קורונה" in notes) == (years[0] <= 2020 <= years[1] and "groups" not in kw)   # only where it applies
    assert ("הקורונה כלולה" in notes) == ("include_covid" in kw)
    assert ("עדיין מקבלים מימון" in notes) == (years[1] >= config.FUNDING_INCOMPLETE_FROM)
    assert ("11 בספטמבר" in notes) == (years[0] <= 2001 and "groups" not in kw)
    radio = at.radio(key="damage_mode")
    assert radio.options == D.MODES and radio.value == D.MODES[0]
    radio.set_value(D.MODES[1]).run(timeout=180)
    assert not at.exception and len(at.get("plotly_chart")) == 1
