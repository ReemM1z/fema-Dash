"""Tests for dashboard/views/trends.py (View 1): figure contract, the timeline brush, render() on edge filters.

Run from the project root: python -m pytest tests/test_trends.py -q
"""
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import config
from dashboard.data import Filters, load_tables, yearly_declarations, yearly_money
from dashboard.views import trends as T

SCRIPT = """
import sys
sys.path.insert(0, {root!r})
from dashboard.data import Filters, load_tables
from dashboard.views.trends import render
render(load_tables(), Filters(**{kw!r}))
"""
REF_NAME = "חלוקת עלויות סטנדרטית 75%"


@pytest.fixture(scope="module")
def t():
    return load_tables()


def inputs(t, **kw):
    f = Filters(**kw)
    return yearly_declarations(t, f), yearly_money(t, f), f.years


def plain(s):
    return s.replace("\u202b", "").replace("\u202c", "")


def test_timeline_default(t):
    decl, money, years = inputs(t)
    fig = T.timeline_figure(decl, money, years)
    bars = [tr for tr in fig.data if tr.type == "bar"]
    assert [plain(b.name) for b in bars] == [config.DECL_LABELS[d] for d in config.DECL_TYPES]   # DR on the baseline
    assert [b.marker.color for b in bars] == [config.DECL_COLORS[d] for d in config.DECL_TYPES]
    assert all(b.yaxis == "y" and len(b.x) == config.LAST_YEAR - config.FIRST_YEAR + 1 for b in bars)  # all years
    lines = {tr.line.color: tr for tr in fig.data if tr.yaxis == "y2"}
    damage, federal = lines[config.DAMAGE_COLOR], lines[config.FEDERAL_COLOR]
    assert damage.fill == "tozeroy" and federal.fill is None and damage.line.width == federal.line.width == 2
    assert list(damage.y) == pytest.approx((money.damage / 1e9).tolist())    # one $B axis for both
    share = next(tr for tr in fig.data if tr.yaxis == "y3")
    assert share.mode == "lines+markers" and list(share.y) == pytest.approx(money.federalShare.tolist(), nan_ok=True)
    assert all(tr.hovertemplate.endswith("<extra></extra>") for tr in fig.data)

    lay = fig.layout
    assert (lay.hovermode, lay.dragmode, lay.selectdirection, lay.barmode) == ("x unified", "select", "h", "stack")
    assert lay.xaxis.range == (config.FIRST_YEAR - 0.5, config.LAST_YEAR + 0.5) and lay.xaxis.matches is None
    assert lay.xaxis2.range == lay.xaxis3.range == (config.MONEY_FROM - 0.5, config.LAST_YEAR + 0.5)   # no empty decades
    assert lay.xaxis2.matches == "x3"
    assert (lay.yaxis2.tickprefix, lay.yaxis2.ticksuffix, lay.yaxis3.tickformat) == ("$", "B", ".0%")
    band = [s for s in lay.shapes if s.fillcolor == config.SELECTION_FILL]
    assert sorted(s.xref for s in band) == ["x", "x2", "x3"] and {(s.x0, s.x1) for s in band} == {(1998.5, 2023.5)}
    ref = [s for s in lay.shapes if s.type == "line"]
    assert len(ref) == 1 and (ref[0].y0, ref[0].yref, ref[0].line.dash) == (T.STANDARD_SHARE, "y3", "dash")
    notes = [plain(a.text) for a in lay.annotations]
    assert {REF_NAME, "מימון חלקי"} <= set(notes)
    peak = money.loc[money.damage.idxmax()]                                   # direct labels at the peak year
    assert f"{config.fmt_money(peak.damage)}  נזק (עלות שיקום מוערכת)" in notes
    assert f"{config.fmt_money(peak.federal)}  מימון פדרלי" in notes


def test_timeline_marks_incomplete_years(t):
    decl, money, years = inputs(t)
    fig = T.timeline_figure(decl, money, years)
    veil = [s for s in fig.layout.shapes if s.layer == "above"]          # lightens 2024+ on the money rows
    assert sorted(s.xref for s in veil) == ["x2", "x3"]
    assert {(s.x0, s.x1) for s in veil} == {(config.FUNDING_INCOMPLETE_FROM - 0.5, config.LAST_YEAR + 0.5)}
    damage = next(tr for tr in fig.data if tr.yaxis == "y2" and tr.line.color == config.DAMAGE_COLOR)
    assert [c.endswith("מימון חלקי") for c in damage.customdata] == money.incomplete.tolist()


def test_timeline_lists_only_present_types(t):
    decl, money, years = inputs(t, groups=("Flood",))                    # floods have no FM declarations
    names = [plain(tr.name) for tr in T.timeline_figure(decl, money, years).data if tr.type == "bar"]
    assert names == [config.DECL_LABELS["DR"], config.DECL_LABELS["EM"]]


def test_timeline_without_money(t):
    decl, money, years = inputs(t, decl_types=("FM",))                   # FM has no PA money
    fig = T.timeline_figure(decl, money, years)
    assert [plain(tr.name) for tr in fig.data if tr.type == "bar"] == [config.DECL_LABELS["FM"]]
    assert "אין נתוני מימון לסינון הנוכחי" in [a.text for a in fig.layout.annotations]
    assert fig.layout.yaxis2.range == (0, 1) and fig.layout.yaxis3.range == (0.5, 1.0)


def test_scatter_default(t):
    _, money, years = inputs(t)
    fig = T.share_scatter_figure(money, years)
    outside, inside, *keys = fig.data
    assert outside.mode == inside.mode == "markers"                          # points only: no connecting line
    assert not [tr for tr in fig.data if tr.mode == "lines" and tr.x != (None,)]   # only the legend key is a line
    assert list(inside.marker.color) == list(range(1999, 2024))
    assert (inside.marker.cmin, inside.marker.cmax) == (config.MONEY_FROM, config.LAST_YEAR)   # a year keeps its color
    assert inside.marker.colorbar.title.text == "שנה" and inside.marker.colorscale[-1][1] == config._BLUE_STEPS[-1]
    assert outside.marker.color == config.CONTEXT_COLOR and set(outside.marker.symbol) == {"circle-open"}  # 2024-26
    assert all(tr.hovertemplate.endswith("<extra></extra>") for tr in (outside, inside))
    assert sorted(int(a.text) for a in fig.layout.annotations) == [1999, 2000, 2017, 2022, 2023]  # ends and extremes
    assert fig.layout.xaxis.type == "log" and all(s.startswith("$") for s in fig.layout.xaxis.ticktext)
    assert fig.layout.yaxis.tickformat == ".0%" and fig.layout.shapes[0].y0 == T.STANDARD_SHARE
    assert [plain(k.name) for k in keys] == ["שנה מחוץ לטווח הנבחר", "מימון חלקי (2024 ואילך)", REF_NAME]
    assert all(k.x == (None,) and k.showlegend for k in keys)                # legend keys carry no data


def test_scatter_range_without_money(t):
    _, money, _ = inputs(t)
    fig = T.share_scatter_figure(money, (1960, 1980))
    assert len(fig.data[1].x) == 0 and not fig.layout.annotations             # nothing coloured, nothing labelled
    assert len(fig.data[0].x) == money.damage.gt(0).sum()                     # every money year stays as context


def test_log_ticks():
    assert T._log_ticks(7.07e8, 8.68e10) == [1e9, 2e9, 5e9, 1e10, 2e10, 5e10, 1e11]
    assert T._log_ticks(1.19e7, 8.37e10) == [1e7, 1e8, 1e9, 1e10, 1e11]      # past three decades: powers of ten
    assert [T._money_tick(v) for v in (1e7, 2e9, 1e11)] == ["$10M", "$2B", "$100B"]


@pytest.mark.parametrize("selection, expected", [
    ({"points": [{"x": 2008}, {"x": 2005}, {"x": 2012}], "box": [{"x": [2004.6, 2012.3]}]}, (2005, 2012)),
    ({"points": [], "box": [{"xref": "x2", "x": [2010.4, 2004.6]}]}, (2005, 2010)),   # money row: no points, box
    ({"points": [], "box": [{"x": [2019.7, 2040.0]}]}, (2020, config.LAST_YEAR)),     # clamped to the data
    ({"points": [], "box": [{"x": [1940.0, 1954.2]}]}, (config.FIRST_YEAR, 1954)),
    ({"points": [], "box": [], "lasso": []}, config.DEFAULT_YEARS),                   # double-click cleared it
    ({"points": [], "box": [{"x": [2005.1, 2005.4]}]}, (2005, 2005)),                 # short drag: that year alone
    ({"points": [], "box": [{"x": [2005.6, 2005.9]}]}, (2006, 2006)),
])
def test_timeline_brush_sets_year_range(monkeypatch, selection, expected):
    state = {"year_range": config.DEFAULT_YEARS, "timeline_chart": {"selection": selection}}
    monkeypatch.setattr(T.st, "session_state", state)
    T._on_timeline_select()
    assert state["year_range"] == expected and all(type(y) is int for y in state["year_range"])


def test_tables(t):
    decl, money, years = inputs(t)
    tl = T.timeline_table(decl, money)
    assert len(tl) == config.LAST_YEAR - config.FIRST_YEAR + 1 and tl.columns[0] == "שנה"
    assert tl["נזק"].isna().sum() == config.MONEY_FROM - config.FIRST_YEAR          # no money before 1999
    assert tl.set_index("שנה").loc[config.PARTIAL_YEAR, "הערה"] == "שנה חלקית, מימון חלקי"
    sc = T.scatter_table(money, years)
    assert (sc["בטווח הנבחר"] == "כן").sum() == 25 and (sc["הערה"] == "מימון חלקי").sum() == 3


@pytest.mark.parametrize("kw, charts, infos", [
    ({}, 2, 0),
    (dict(years=(config.FIRST_YEAR, config.LAST_YEAR), include_covid=True), 2, 0),
    (dict(groups=("Flood",)), 2, 0),
    (dict(years=(2024, 2026)), 2, 0),        # incomplete funding: drawn lighter, no note needed
    (dict(years=(1960, 1980)), 2, 1),        # no money in range: gray context + a note
    (dict(decl_types=("FM",)), 1, 2),        # no PA money: declarations only
    (dict(groups=()), 0, 1),                 # nothing to draw
])
def test_render(kw, charts, infos):
    at = AppTest.from_string(SCRIPT.format(root=str(config.ROOT), kw=kw)).run(timeout=180)
    assert not at.exception
    assert (len(at.get("plotly_chart")), len(at.info), len(at.dataframe)) == (charts, infos, charts)
    assert at.header[0].value == "מגמות לאורך זמן: האם ההכרזות עולות יחד עם הנזק והמימון?"
    assert [e.label for e in at.expander] == ["הצגה כטבלה"] * charts


def test_index_mode_without_base_hides_the_chart():
    """COVID alone has no data in the base years: one note, no empty axes, and the scatter below still drawn."""
    at = AppTest.from_string(SCRIPT.format(root=str(config.ROOT), kw=dict(groups=("Biological",), include_covid=True)))
    at.session_state["timeline_mode"] = T.MODES[1]
    at.run(timeout=180)
    assert not at.exception
    assert len(at.get("plotly_chart")) == 1 and [i.value for i in at.info if i.value.startswith("אין מדד לאף סדרה")]


def test_render_single_year_text():
    at = AppTest.from_string(SCRIPT.format(root=str(config.ROOT), kw=dict(years=(1970, 1970)))).run(timeout=180)
    assert not at.exception
    assert "(1970)" in at.caption[0].value and "(1970)" in at.info[0].value      # not "1970–1970"


def test_index_mode(t):
    """Index mode: each series = 100 at the mean of the base years, one log axis, incomplete years cut."""
    decl, money, years = inputs(t)
    s = T.index_series(decl, money)
    b0, b1 = config.INDEX_BASE_YEARS
    assert s.damage_index.notna().any() and s[s.year >= config.FUNDING_INCOMPLETE_FROM].damage_index.isna().all()
    assert s[s.year == config.LAST_YEAR].total_index.isna().all()                 # 2026 is partial
    raw = s.damage.where(s.year.between(b0, b1)).mean()
    smooth = s.damage.rolling(config.INDEX_SMOOTH, center=True, min_periods=1).mean()
    assert (smooth / raw * 100)[s.year == 2010].iloc[0] == pytest.approx(s.loc[s.year == 2010, "damage_index"].iloc[0])
    fig = T.index_figure(decl, money, years)
    assert fig.layout.yaxis.type == "log" and len(fig.data) == 3 and all(tr.mode == "lines" for tr in fig.data)
    assert fig.layout.dragmode == "select"                                          # the brush still sets the years


@pytest.mark.parametrize("group", config.GROUP_ORDER)
def test_index_mode_rare_groups(t, group):
    """Years with no damage are gaps on the log axis, and a series without a base is dropped: never an error."""
    for decl_types in (tuple(config.DECL_TYPES), ("EM",)):
        args = inputs(t, groups=(group,), decl_types=decl_types, include_covid=True, real_dollars=True)
        fig = T.index_figure(*args)
        assert all(not v <= 0 for tr in fig.data for v in tr.y)
