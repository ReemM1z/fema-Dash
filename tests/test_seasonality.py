"""Tests for dashboard/views/seasonality.py (View 3): figure contract, T5 sentence, render() on edge filters.

Run from the project root: python -m pytest tests/test_seasonality.py -q
"""
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import config
from dashboard.data import Filters, load_tables, monthly_damage, monthly_declaration_share, season_declarations
from dashboard.views import seasonality as S

ALL_COVID = dict(years=(config.FIRST_YEAR, config.LAST_YEAR), include_covid=True)
SCRIPT = """
import sys
sys.path.insert(0, {root!r})
from dashboard.data import Filters, load_tables
from dashboard.views.seasonality import render
render(load_tables(), Filters(**{kw!r}))
"""


@pytest.fixture(scope="module")
def t():
    return load_tables()


def inputs(t, **kw):
    f = Filters(**kw)
    return monthly_declaration_share(t, f), monthly_damage(t, f)


def plain(s):
    return s.replace("\u202b", "").replace("\u202c", "")


def test_rtl_wraps_every_line():
    assert S.rtl("א<br>ב") == "\u202bא\u202c<br>\u202bב\u202c"


def test_seasons_cover_the_year_once():
    assert sorted(m for months in S.SEASONS.values() for m in months) == list(range(1, 13))
    assert S.SEASONS["חורף"] == [12, 1, 2]                              # the winter is not cut in two


def test_types_are_sorted_by_name_and_other_is_last():
    order = [config.GROUP_LABELS[g] for g in S.by_name(config.GROUP_ORDER)]
    assert order[-1] == "אחר" and order[:-1] == sorted(order[:-1])


def test_season_figure(t):
    ms, _ = inputs(t)
    fig = S.season_figure(ms)
    groups = S.by_name(set(ms.disasterGroup))
    assert len(fig.data) == 4 and {tr.type for tr in fig.data} == {"bar"}
    for tr, season in zip(fig.data, S.SEASONS):
        assert [plain(y) for y in tr.y] == [config.GROUP_LABELS[g] for g in groups] and tr.orientation == "h"
        assert list(tr.marker.color) == [config.GROUP_COLORS[g] for g in groups] and set(tr.marker.opacity) == {1}
        assert [tuple(c[2:]) for c in tr.customdata] == [(g, season) for g in groups]      # what a click reads
        assert tr.hovertemplate.endswith("<extra></extra>")
    assert fig.layout.yaxis.autorange == "reversed"                     # the names read top-down
    x = pd.DataFrame([tr.x for tr in fig.data], columns=groups)
    assert x.sum().tolist() == pytest.approx([1] * len(groups))         # each type adds up to 100% over the seasons
    winter = ms[(ms.disasterGroup == "Winter") & ms.month.isin([12, 1, 2])].share.sum()
    assert x.loc[0, "Winter"] == pytest.approx(winter) and x["Winter"].idxmax() == 0
    assert len({tuple(fig.layout[f"xaxis{i}"].range) for i in ("", 2, 3, 4)}) == 1    # one length scale


def test_picked_bars_stand_out(t):
    ms, _ = inputs(t)
    def full(**kw):
        return {tuple(c[2:]) for tr in S.season_figure(ms, **kw).data for c, o in zip(tr.customdata, tr.marker.opacity) if o == 1}
    assert full(group="Flood", season="אביב") == {("Flood", "אביב")}
    assert full(group="Flood") == {("Flood", s) for s in S.SEASONS}


def test_damage_figure(t):
    _, md = inputs(t)
    fig = S.damage_figure(md)
    months = [m for season in S.SEASONS.values() for m in season]
    assert [m for tr in fig.data for m in tr.x] == [config.MONTHS_HE[m - 1] for m in months]
    assert [v for tr in fig.data for v in tr.y] == pytest.approx(md.set_index("month").share[months].tolist())
    assert {tr.marker.color for tr in fig.data} == {config.TREND_DAMAGE}        # one colour for every month
    autumn = md[md.month.isin([9, 10, 11])].share.sum()
    assert f"{autumn:.0%}" in fig.layout.xaxis4.title.text       # the season's total under its months
    top = S.season_figure(inputs(t)[0])
    assert top.layout.margin.l == fig.layout.margin.l                   # the seasons' columns line up
    for i, season in zip(("", 2, 3, 4), S.SEASONS):                     # months in the colour of their season
        assert fig.layout[f"xaxis{i}"].tickfont.color == config.SEASON_COLORS[season]
        assert any(season in a.text and config.SEASON_COLORS[season] in a.text for a in top.layout.annotations)


def test_percentages_are_small_and_plain(t):
    ms, md = inputs(t)
    top, bottom = S.season_figure(ms), S.damage_figure(md)
    for tr in [*top.data, *bottom.data]:
        assert tr.textfont.size == S.PERCENT_PX and not any("<b>" in text for text in tr.text)
    assert not any("<b>" in bottom.layout[f"xaxis{i}"].title.text for i in ("", 2, 3, 4))


def test_other_is_broken_down(t):
    for f in (Filters(), Filters(years=(config.FIRST_YEAR, config.LAST_YEAR), include_covid=True)):
        d = season_declarations(t, f)
        kinds = S.breakdown(d, "Other")
        assert kinds.sum() == (d.disasterGroup == "Other").sum() and kinds.get("שונות", 0) <= 4     # nearly all are named
        by_season = sum(S.breakdown(d, "Other", s).sum() for s in S.SEASONS)
        assert by_season == kinds.sum()
    d = season_declarations(t, Filters())
    assert "רק 26 מתוך 3,032 ההכרזות" in S.other_summary(d) and "הפסקת חשמל (4)" in S.other_summary(d)
    assert S.other_summary(d[d.disasterGroup == "Flood"]) == ""


@pytest.mark.parametrize("group", config.GROUP_ORDER)
def test_detail_figure(t, group):
    f = Filters(include_covid=True)
    d, (ms, _) = season_declarations(t, f), inputs(t, include_covid=True)
    parts, months = S.detail_figure(d, group, "קיץ").data
    assert sum(months.y) == ms[ms.disasterGroup == group].nDeclarations.sum()
    assert [o == 1 for o in months.marker.opacity] == [False] * 6 + [True] * 3 + [False] * 3
    assert sum(parts.x) <= sum(months.y[6:9]) and len(parts.y) <= 12


def test_click_picks_and_clears(monkeypatch):
    def click(point):
        state["chart"] = {"selection": {"points": [{"customdata": [9, 26, *point]}]}}
        S._pick_from_click("chart")
        return state["season_type"], state["season_name"]
    state = {}
    monkeypatch.setattr(S.st, "session_state", state)
    assert click(("Other", "קיץ")) == ("Other", "קיץ")
    assert click(("Other", "חורף")) == ("Other", "חורף")
    assert click(("Other", "חורף")) == (None, None) and state["season_click"] == 3


def test_damage_summary():
    share = [0.02] * 12
    share[7], share[8], share[9] = 0.2, 0.47, 0.14
    md = pd.DataFrame({"month": range(1, 13), "damage": [s * 1e9 for s in share], "share": share})
    assert S.damage_summary(md, (1999, 2023)) == (
        "**81% מהנזק המוערך** בשנים 1999–2023 נגרם באסונות שהתחילו בספטמבר, באוגוסט ובאוקטובר; ספטמבר לבדו: 47%.")
    one = md.assign(share=[0.0] * 8 + [1.0] + [0.0] * 3)
    assert S.damage_summary(one, (2005, 2005)) == "**100% מהנזק המוערך** בשנת 2005 נגרם באסונות שהתחילו בספטמבר."
    assert S.damage_summary(md, (1953, 2026)).startswith("**81% מהנזק המוערך** בשנים 1999–2026 ")   # money starts 1999


@pytest.mark.parametrize("kw, charts, infos, tables", [   # tables: 2 = with money, 1 = declarations only: also the chart count
    ({}, 2, 0, 2),
    (ALL_COVID, 2, 0, 2),
    (dict(groups=("Flood",)), 2, 0, 2),
    (dict(years=(2024, 2026)), 2, 0, 2),
    (dict(years=(1960, 1980)), 1, 1, 1),      # no money: declarations only + note
    (dict(years=(1990, 1998)), 1, 1, 1),      # 1998's 3%-coverage money is not drawn
    (dict(decl_types=("FM",)), 1, 1, 1),      # FM has no PA money
    (dict(groups=()), 0, 1, 0),               # nothing to draw
])
def test_render(kw, charts, infos, tables):
    at = AppTest.from_string(SCRIPT.format(root=str(config.ROOT), kw=kw)).run(timeout=180)
    assert not at.exception
    assert (len(at.get("plotly_chart")), len(at.info), len(at.dataframe)) == (charts, infos, 0)   # no tables
    y0, y1 = kw.get("years", config.DEFAULT_YEARS)
    money = tables == 2
    if infos and charts:
        assert str(config.MONEY_FROM) in at.info[0].value if y1 < config.MONEY_FROM else "FM" in at.info[0].value
    notes = " ".join(c.value for c in at.caption)
    assert ("קורונה" in notes) == ("include_covid" in kw)
    assert ("עדיין מקבלים מימון" in notes) == (money and y1 >= config.FUNDING_INCOMPLETE_FROM)
    assert ("עמודות הנזק המוערך מתחילות" in notes) == (money and y0 < config.MONEY_FROM)
    assert ("שנה חלקית" in notes) == (y1 == config.PARTIAL_YEAR)
    assert any("מהנזק המוערך**" in m.value for m in at.markdown) == money       # the T5 sentence under the bars
    if charts:                                                                  # picking a type opens its details
        box = at.selectbox(key="season_type")
        box.set_value(S.by_name(kw.get("groups", ["Fire"]))[0]).run(timeout=180)
        assert not at.exception and len(at.get("plotly_chart")) == charts + 1
