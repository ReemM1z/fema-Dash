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


def test_default_figure(t):
    ms, md = inputs(t)
    fig = S.seasonality_figure(ms, md)
    heat, bars = fig.data
    assert (heat.type, bars.type) == ("heatmap", "bar")
    groups = [g for g in config.GROUP_ORDER if g in set(ms.disasterGroup)]
    assert [plain(y) for y in heat.y] == [config.GROUP_LABELS[g] for g in groups]
    assert fig.layout.yaxis.autorange == "reversed"                     # GROUP_ORDER reads top-down
    assert list(heat.x) == list(bars.x) == config.MONTHS_HE
    assert fig.layout.xaxis.matches == "x2"                             # each column sits above its bar
    z = pd.DataFrame(heat.z)
    assert z.sum(axis=1).tolist() == pytest.approx([1] * len(groups))   # row-normalised
    assert [list(c) for c in heat.colorscale] == [list(c) for c in config.SEQUENTIAL_HEAT]
    assert heat.colorscale[0][1] == "#f7fbff"                                  # 0% reads as empty (near-white)
    assert heat.zmin == 0 and heat.zmax == pytest.approx(z.to_numpy().max()) and heat.colorbar.ticktext is None
    assert bars.marker.color == config.DAMAGE_COLOR
    assert bars.y.tolist() == pytest.approx(md.share.tolist())
    assert all(tr.hovertemplate.endswith("<extra></extra>") for tr in fig.data)
    assert fig.layout.height == len(groups) * S.HEAT_ROW_PX + S.GAP_PX + S.BAR_PX + S.MARGIN_T + S.MARGIN_B


def test_selective_labels(t):
    ms, md = inputs(t)
    fig = S.seasonality_figure(ms, md)
    heat, bars = fig.data
    z, text = pd.DataFrame(heat.z), pd.DataFrame(heat.text)
    labelled = text.ne("")
    assert labelled.equals(z.eq(z.max(axis=1), axis=0))                 # only each row's peak month
    assert [t for t in bars.text if t] == ["47%"] and bars.text[8] == "47%"   # September, the damage peak


def test_covid_row_does_not_wash_out_the_scale(t):
    ms, md = inputs(t, **ALL_COVID)
    heat = S.seasonality_figure(ms, md).data[0]
    assert heat.zmax == S.ZMAX_CAP and list(heat.colorbar.ticktext) == ["0%", "20%", "40%+"]
    bio = [plain(y) for y in heat.y].index(config.GROUP_LABELS["Biological"])
    assert heat.text[bio][0] == "100%"                                  # the clipped cell still shows its value


@pytest.mark.parametrize("kw", [dict(years=(1960, 1980)), dict(decl_types=("FM",)), dict(groups=("Fire",)),
                                dict(groups=("Biological",), include_covid=True)])
def test_heatmap_only_and_few_rows(t, kw):
    ms, md = inputs(t, **kw)
    has_money = md.damage.sum() > 0
    fig = S.seasonality_figure(ms, md if has_money else None)
    assert len(fig.data) == 1 + has_money and ("yaxis2" in fig.layout.to_plotly_json()) == has_money
    assert fig.layout.xaxis.side == "top" and fig.layout.xaxis.showticklabels   # months stay labelled
    heat_px = max(len(fig.data[0].y) * S.HEAT_ROW_PX, S.HEAT_MIN_PX)
    paper = heat_px + has_money * (S.GAP_PX + S.BAR_PX)
    assert fig.layout.height == paper + S.MARGIN_T + S.MARGIN_B
    domain = fig.layout.yaxis.domain                                     # the colorbar spans the rows exactly
    assert (domain[1] - domain[0]) * paper == pytest.approx(heat_px) == fig.data[0].colorbar.len
    assert fig.data[0].colorbar.ypad == 0 and fig.data[0].colorbar.y == 1 == domain[1]


def test_damage_summary():
    share = [0.02] * 12
    share[7], share[8], share[9] = 0.2, 0.47, 0.14
    md = pd.DataFrame({"month": range(1, 13), "damage": [s * 1e9 for s in share], "share": share})
    assert S.damage_summary(md, (1999, 2023)) == (
        "**81% מהנזק** בשנים 1999–2023 נגרם באסונות שהתחילו בספטמבר, באוגוסט ובאוקטובר; ספטמבר לבדו: 47%.")
    one = md.assign(share=[0.0] * 8 + [1.0] + [0.0] * 3)
    assert S.damage_summary(one, (2005, 2005)) == "**100% מהנזק** בשנת 2005 נגרם באסונות שהתחילו בספטמבר."
    assert S.damage_summary(md, (1953, 2026)).startswith("**81% מהנזק** בשנים 1999–2026 ")   # money starts 1999


@pytest.mark.parametrize("kw, charts, infos, tables", [
    ({}, 1, 0, 2),
    (ALL_COVID, 1, 0, 2),
    (dict(groups=("Flood",)), 1, 0, 2),
    (dict(years=(2024, 2026)), 1, 0, 2),
    (dict(years=(1960, 1980)), 1, 1, 1),      # no money: heatmap only + note
    (dict(years=(1990, 1998)), 1, 1, 1),      # 1998's 3%-coverage money is not drawn
    (dict(decl_types=("FM",)), 1, 1, 1),      # FM has no PA money
    (dict(groups=()), 0, 1, 0),               # nothing to draw
])
def test_render(kw, charts, infos, tables):
    at = AppTest.from_string(SCRIPT.format(root=str(config.ROOT), kw=kw)).run(timeout=180)
    assert not at.exception
    assert (len(at.get("plotly_chart")), len(at.info), len(at.dataframe)) == (charts, infos, tables)
    assert at.header[0].value == "מתי בשנה פוגע כל סוג אסון, ומתי נגרם הנזק?"
    y0, y1 = kw.get("years", config.DEFAULT_YEARS)
    money = tables == 2
    if infos and charts:
        assert str(config.MONEY_FROM) in at.info[0].value if y1 < config.MONEY_FROM else "FM" in at.info[0].value
    notes = " ".join(c.value for c in at.caption)
    assert ("קורונה" in notes) == ("include_covid" in kw)
    assert ("עדיין מקבלים מימון" in notes) == (money and y1 >= config.FUNDING_INCOMPLETE_FROM)
    assert ("עמודות הנזק מתחילות" in notes) == (money and y0 < config.MONEY_FROM)
    assert ("שנה חלקית" in notes) == (y1 == config.PARTIAL_YEAR)
    assert any("מהנזק**" in m.value for m in at.markdown) == money       # the T5 sentence under the bars
