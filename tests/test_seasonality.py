"""Tests for dashboard/views/seasonality.py (View 3): figure contract, T5 sentence, render() on edge filters.

Run from the project root: python -m pytest tests/test_seasonality.py -q
"""
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import config
from dashboard.data import Filters, load_tables, monthly_damage, monthly_declaration_share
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


def test_default_figure(t):
    ms, md = inputs(t)
    fig = S.seasonality_figure(ms, md)
    top, bottom = fig.data[::2], fig.data[1::2]
    groups = [g for g in config.GROUP_ORDER if g in set(ms.disasterGroup)]
    assert len(top) == len(bottom) == 4 and {tr.type for tr in fig.data} == {"bar"}
    for tr in top:
        assert [plain(y) for y in tr.y] == [config.GROUP_LABELS[g] for g in groups] and tr.orientation == "h"
        assert list(tr.marker.color) == [config.GROUP_COLORS[g] for g in groups]
    assert fig.layout.yaxis.autorange == "reversed"                     # GROUP_ORDER reads top-down
    x = pd.DataFrame([tr.x for tr in top], columns=groups)
    assert x.sum().tolist() == pytest.approx([1] * len(groups))         # each type adds up to 100% over the seasons
    winter = ms[(ms.disasterGroup == "Winter") & ms.month.isin([12, 1, 2])].share.sum()
    assert x.loc[0, "Winter"] == pytest.approx(winter) and x["Winter"].idxmax() == 0
    assert len({tuple(fig.layout[f"xaxis{i}"].range) for i in ("", 2, 3, 4)}) == 1    # one length scale
    months = [m for season in S.SEASONS.values() for m in season]
    assert [m for tr in bottom for m in tr.x] == [config.MONTHS_HE[m - 1] for m in months]
    assert [v for tr in bottom for v in tr.y] == pytest.approx(md.set_index("month").share[months].tolist())
    colors = [c for tr in bottom for c in tr.marker.color]
    assert len(colors) == 12 and config.green_red([1])[0] in colors           # the largest month is the reddest
    assert all(tr.hovertemplate.endswith("<extra></extra>") for tr in fig.data)
    autumn = md[md.month.isin([9, 10, 11])].share.sum()
    assert f"<b>{autumn:.0%}</b>" in fig.layout.xaxis8.title.text       # the season's total under its months
    assert fig.layout.height == len(groups) * S.ROW_PX + S.GAP_PX + S.BAR_PX + S.MARGIN_T + S.MARGIN_B


def test_only_the_peak_season_is_bold(t):
    ms, md = inputs(t)
    share, _ = S.season_share(ms)
    text = pd.DataFrame([tr.text for tr in S.seasonality_figure(ms, md).data[::2]], columns=share.index).T
    bold = text.apply(lambda c: c.str.startswith("<b>")).to_numpy()
    assert (bold == share.eq(share.max(axis=1), axis=0).to_numpy()).all()


@pytest.mark.parametrize("kw", [dict(years=(1960, 1980)), dict(decl_types=("FM",)), dict(groups=("Fire",)),
                                dict(groups=("Biological",), include_covid=True)])
def test_no_money_and_few_rows(t, kw):
    ms, md = inputs(t, **kw)
    has_money = md.damage.sum() > 0
    fig = S.seasonality_figure(ms, md if has_money else None)
    assert len(fig.data) == 4 * (1 + has_money) and ("yaxis5" in fig.layout.to_plotly_json()) == has_money
    names = " ".join(a.text for a in fig.layout.annotations)
    assert all(season in names for season in S.SEASONS)                 # the columns stay named
    paper = len(fig.data[0].y) * S.ROW_PX + has_money * (S.GAP_PX + S.BAR_PX)
    assert fig.layout.height == paper + S.MARGIN_T + S.MARGIN_B


def test_damage_summary():
    share = [0.02] * 12
    share[7], share[8], share[9] = 0.2, 0.47, 0.14
    md = pd.DataFrame({"month": range(1, 13), "damage": [s * 1e9 for s in share], "share": share})
    assert S.damage_summary(md, (1999, 2023)) == (
        "**81% מהנזק המוערך** בשנים 1999–2023 נגרם באסונות שהתחילו בספטמבר, באוגוסט ובאוקטובר; ספטמבר לבדו: 47%.")
    one = md.assign(share=[0.0] * 8 + [1.0] + [0.0] * 3)
    assert S.damage_summary(one, (2005, 2005)) == "**100% מהנזק המוערך** בשנת 2005 נגרם באסונות שהתחילו בספטמבר."
    assert S.damage_summary(md, (1953, 2026)).startswith("**81% מהנזק המוערך** בשנים 1999–2026 ")   # money starts 1999


@pytest.mark.parametrize("kw, charts, infos, tables", [   # tables: 2 = with money, 1 = declarations only (the old table count)
    ({}, 1, 0, 2),
    (ALL_COVID, 1, 0, 2),
    (dict(groups=("Flood",)), 1, 0, 2),
    (dict(years=(2024, 2026)), 1, 0, 2),
    (dict(years=(1960, 1980)), 1, 1, 1),      # no money: declarations only + note
    (dict(years=(1990, 1998)), 1, 1, 1),      # 1998's 3%-coverage money is not drawn
    (dict(decl_types=("FM",)), 1, 1, 1),      # FM has no PA money
    (dict(groups=()), 0, 1, 0),               # nothing to draw
])
def test_render(kw, charts, infos, tables):
    at = AppTest.from_string(SCRIPT.format(root=str(config.ROOT), kw=kw)).run(timeout=180)
    assert not at.exception
    assert (len(at.get("plotly_chart")), len(at.info), len(at.dataframe)) == (charts, infos, 0)   # no tables
    assert at.header[0].value == "מתי בשנה פוגע כל סוג אסון, ומתי נגרם הנזק המוערך?"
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
