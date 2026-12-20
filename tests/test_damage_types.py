"""Tests for dashboard/views/damage_types.py (View 2, T2): figure contract, circle labels, table, render() on edge filters.

Run from the project root: python -m pytest tests/test_damage_types.py -q
"""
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


def rows(fig):
    """The disaster-type rows; the last trace is the size key."""
    assert fig.data[-1].uid == "size key"
    return fig.data[:-1]


def labels(fig):
    """(year, group) of every labelled circle."""
    return {(x, tr.uid) for tr in rows(fig) for x, text in zip(tr.x, tr.text) if text}


def synthetic(totals, groups=("Hurricane/Tropical", "Flood")):
    """year -> $B, all of it in the first group; the other groups get zeros (they still count as shown groups)."""
    return pd.DataFrame([(y, g, v * 1e9 if g == groups[0] else 0.0) for y, v in totals.items() for g in groups],
                        columns=["year", "disasterGroup", "damage"])


def test_default_figure(t):
    df = frame(t)
    fig = D.damage_figure(df)
    groups = [g for g in config.GROUP_ORDER if g in set(df.disasterGroup)]
    assert [tr.uid for tr in rows(fig)] == groups
    assert list(fig.layout.yaxis.categoryarray) == [config.GROUP_LABELS[g] for g in groups]
    assert list(fig.layout.yaxis.range) == [len(groups) - 0.5, -0.5]    # GROUP_ORDER reads top-down
    for tr, g in zip(rows(fig), groups):
        d = df[(df.disasterGroup == g) & (df.damage > 0)]
        assert set(tr.y) == {config.GROUP_LABELS[g]} and sorted(tr.x) == d.year.tolist()    # no circle for $0
        sizes = [D.diameter(v, df.damage.max()) for v in sorted(d.damage, reverse=True)]
        assert list(tr.marker.size) == pytest.approx(sizes) and tr.marker.opacity == 1    # small ones on top
        assert set(tr.marker.color) == {config.GROUP_COLORS[g]}         # nothing tinted before 2024
        assert tr.hovertemplate.endswith("<extra></extra>")
    assert max(max(tr.marker.size) for tr in rows(fig)) == pytest.approx(D.MAX_D) and D.MAX_D + D.LABEL_PX <= D.ROW_PX
    assert fig.layout.showlegend is False and fig.layout.xaxis.dtick == 2 and len(fig.layout.annotations) == 1    # the key title
    hurricane = "Hurricane/Tropical"
    assert {(2017, hurricane), (2005, hurricane), (2012, hurricane)} <= labels(fig)
    assert {g for _, g in labels(fig)} == set(groups)                   # the peak year of every type is named
    top = df.damage.max()
    assert f"2017<br><b>{config.fmt_money(top)}</b>" in fig.data[0].text


def test_percent_mode_sizes_are_shares_of_the_year(t):
    fig = D.damage_figure(frame(t, **ALL_COVID), percent=True)
    area = pd.concat([pd.Series(tr.marker.size, index=tr.x) for tr in rows(fig)]) ** 2 / D.MAX_D_SHARE ** 2
    total = area.groupby(level=0).sum()
    assert total.between(1 - 1e-9, 1.05).all()                          # areas add up to 100% (a bit over: MIN_D)
    assert not labels(fig) and list(fig.data[-1].text) == ["100%", "50%", "25%", "10%"]


def test_sizes_and_key():
    top = 110e9
    assert D.diameter(top, top) == D.MAX_D and D.diameter(1e6, top) == D.MIN_D
    assert D.diameter(568e6, top) > 2.5 * D.diameter(11e6, top)         # the small damages can be told apart
    assert D.diameter(top, top) > 2 * D.diameter(5e9, top)              # ... and the jumps still stand out
    assert D.size_key(top)[1] == ["$100B", "$10B", "$1B", "$100M"]
    assert D.size_key(132e6)[1] == ["$100M", "$10M", "$1M", "$100K"]


def test_incomplete_years_are_tinted_and_noted(t):
    fig = D.damage_figure(frame(t, years=(2020, 2026)))
    for tr in rows(fig):
        color = config.GROUP_COLORS[tr.uid]
        assert list(tr.marker.color) == [D.tint(color) if y >= config.FUNDING_INCOMPLETE_FROM else color for y in tr.x]
    assert [a.text for a in fig.layout.annotations][1:] == ["מימון חלקי: 2024-2026"]
    note = {x: c[3] for tr in rows(fig) for x, c in zip(tr.x, tr.customdata)}
    assert (note[2023], note[2024], note[2026]) == ("", "<br>מימון חלקי", "<br>שנה חלקית, מימון חלקי")
    assert fig.layout.xaxis.dtick == 1


def test_tint():
    assert D.tint("#257de0") == "#a8cbf3"                               # 40% over white
    assert (D.tint("#257de0", 1), D.tint("#257de0", 0)) == ("#257de0", "#ffffff")


def test_peak_cells():
    def cells(df, **kw):
        return [(df.year[i], df.disasterGroup[i]) for i in D.peak_cells(df, **kw)]
    df = synthetic({2000: 1, 2004: 50, 2005: 30, 2009: 10})
    h = "Hurricane/Tropical"
    assert cells(df) == [(2004, h), (2009, h)]                          # 2005's label would cover 2004's
    df.loc[(df.year == 2005) & (df.disasterGroup == "Flood"), "damage"] = 1e6
    assert cells(df) == [(2004, h), (2009, h), (2005, "Flood")]         # every type's largest, however small
    assert cells(synthetic({2000: 0, 2001: 0})) == []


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
    assert "מוצג כנקודה בגודל קבוע" in notes                             # the size floor is stated
    radio = at.radio(key="damage_mode")
    assert radio.options == D.MODES and radio.value == D.MODES[0]
    radio.set_value(D.MODES[1]).run(timeout=180)
    assert not at.exception and len(at.get("plotly_chart")) == 1
