"""Tests for dashboard/views/geography.py (View 4): figure builders, brushing callbacks, tables and render().

Run from the project root: python -m pytest tests/test_geography.py -q
"""
import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import config as C
from dashboard import data as D
from dashboard.views import geography as G

ORLEANS, LOS_ANGELES, SAN_JUAN = "22071", "06037", "72127"
SCRIPT = """
import sys
sys.path.insert(0, {root!r})
from dashboard.data import Filters, load_tables
from dashboard.views.geography import render
render(load_tables(), Filters(**{kw!r}))
"""


@pytest.fixture(scope="module")
def t():
    return D.load_tables()


@pytest.fixture(scope="module")
def default(t):
    cs = D.county_stats(t, D.Filters())
    return cs, cs.attrs["median"], D.state_stats(t, D.Filters())


@pytest.fixture(scope="module")
def geo():
    return D.load_counties_geojson()


@pytest.fixture(scope="module")
def labels(t):
    opts = D.county_options(t)
    return dict(zip(opts.fips, opts.label))


def test_formatters():
    assert [G._pow10(k) for k in (3, 6, 8, 9, 10)] == ["$1K", "$1M", "$100M", "$1B", "$10B"]
    assert (G._pts(0.134), G._pts(-0.2), G._pts(0.004)) == ("+13", "-20", "0")
    assert G._md("$1M עד $2M") == "\\$1M עד \\$2M"           # a $...$ pair would render as LaTeX
    assert G._rtl("א") == "\u202bא\u202c"


def test_selected_fips_from():
    sel = {"points": [{"customdata": [ORLEANS, "Orleans, LA"]}, {"customdata": [LOS_ANGELES]},
                      {"customdata": [ORLEANS]}, {"customdata": None}, {}]}
    assert G.selected_fips_from(sel) == [ORLEANS, LOS_ANGELES]
    assert G.selected_fips_from(None) == [] and G.selected_fips_from({"points": []}) == []


def test_scatter_callbacks_write_selected_fips(monkeypatch):
    fake = {"county_scatter": {"selection": {"points": [{"customdata": [ORLEANS, "Orleans, LA"]},
                                                        {"customdata": [LOS_ANGELES]}], "box": [], "lasso": []}}}
    monkeypatch.setattr(G.st, "session_state", fake)
    G._on_scatter_select()
    assert fake["selected_fips"] == [ORLEANS, LOS_ANGELES]
    G._clear_selection()
    assert fake["selected_fips"] == []


def test_map_federal(default, geo, labels):
    cs, median, _ = default
    fig = G.map_figure(cs, median, geo, G.MEASURE_FEDERAL, labels)
    base, data, states = fig.data
    ids = {ft["id"] for ft in geo["features"]}
    assert set(base.locations).isdisjoint(data.locations)                      # every polygon drawn once
    assert set(base.locations) | set(data.locations) == ids
    fed = cs.set_index("fips").federal
    assert set(data.locations) == ids & set(fed[fed > 0].index)
    assert np.allclose(data.z, np.log10(fed[list(data.locations)]))
    assert [list(c) for c in data.colorscale] == [list(c) for c in C.SEQUENTIAL_BLUE]
    assert base.colorscale[0][1] == C.NO_DATA and base.marker.line.color == C.SURFACE
    assert {"$1M", "$1B"} <= set(data.colorbar.ticktext) and all(s.startswith("$") for s in data.colorbar.ticktext)
    assert states.locationmode == "USA-states" and states.hoverinfo == "skip"
    assert all(tr.hovertemplate.endswith("<extra></extra>") for tr in (base, data))
    assert fig.layout.geo.scope == "usa"
    assert data.marker.line.width <= 0.3 and not any(ft["properties"] for ft in data.geojson["features"])


def test_map_ratio_outlines_brushed_and_searched(default, geo, labels):
    cs, median, _ = default
    fig = G.map_figure(cs, median, geo, G.MEASURE_RATIO, labels, selected=[ORLEANS, LOS_ANGELES], searched=ORLEANS)
    tr = {x.name: x for x in fig.data}
    assert list(tr) == ["no-data", "data", "states", "selected", "searched", "search-ring"]
    ratio = cs.set_index("fips").ratioVsMedian.dropna()
    assert set(tr["data"].locations) == set(ratio.index) & {ft["id"] for ft in geo["features"]}
    assert (tr["data"].zmin, tr["data"].zmax, tr["data"].zmid) == (-G.RATIO_LIMIT, G.RATIO_LIMIT, 0)
    assert [list(c) for c in tr["data"].colorscale] == [list(c) for c in C.DIVERGING_RED_BLUE]
    assert tr["data"].colorbar.ticktext[0] == "≤-30" and tr["data"].colorbar.ticktext[-1] == "+30"
    assert f"({median:.0%})" in tr["data"].colorbar.title.text
    assert tr["no-data"].marker.line.color == C.CONTEXT_COLOR      # mesh: "no ratio" must not read as the median
    assert list(tr["selected"].locations) == [ORLEANS, LOS_ANGELES] and tr["selected"].marker.line.color == C.INK
    assert tr["searched"].marker.line.width > tr["selected"].marker.line.width


def test_hover_text_explains_missing_ratio(default):
    cs, _, _ = default
    first = lambda mask: G._customdata(G.with_labels(cs[mask]).head(1))[0]
    ok = first(cs.fundingRatio.notna())
    small = first(cs.fundingRatio.isna() & cs.damage.between(1, C.MIN_DAMAGE_FOR_RATIO - 1))
    outside = first(cs.fundingRatio.isna() & (cs.damage >= C.MIN_DAMAGE_FOR_RATIO))
    none = first(cs.damage == 0)
    assert ok[2].startswith("$") and ok[4].endswith("נק׳ מהחציון)")
    assert small[4] == "לא מחושב: נזק קטן מ-$1M"
    assert outside[4] == "לא מחושב: מחוץ לטווח 25%–100%"
    assert (none[4], none[6]) == ("—", "—")


def test_state_bars(default):
    _, _, ss = default
    bar = G.state_bars_figure(ss).data[0]
    assert len(bar.y) == G.TOP_STATES and bar.y[-1] == "Puerto Rico (PR)"      # largest on top
    assert list(bar.x) == sorted(bar.x)
    assert bar.marker.color == C.FEDERAL_COLOR and bar.textposition == "outside"
    assert list(bar.text) == [C.fmt_money(v) for v in bar.x]
    assert "Statewide" in bar.hovertemplate and bar.hovertemplate.endswith("<extra></extra>")


def test_scatter(default):
    cs, median, _ = default
    fig = G.scatter_figure(cs, median, selected=[ORLEANS, LOS_ANGELES], searched=ORLEANS)
    line, pts, search = fig.data
    d = cs.dropna(subset=["ratioVsMedian"])
    assert len(pts.x) == len(d) and set(pts.customdata[:, 0]) == set(d.fips)
    assert list(line.y) == [0, 0] and line.hoverinfo == "skip"                 # median line drawn under the points
    assert fig.layout.xaxis.type == "log" and fig.layout.xaxis.ticktext[:2] == ("$1M", "$10M")
    assert "0" in fig.layout.yaxis.ticktext and fig.layout.yaxis.automargin
    assert sorted(pts.customdata[list(pts.selectedpoints), 0]) == sorted([ORLEANS, LOS_ANGELES])
    assert list(search.customdata[:, 0]) == [ORLEANS]
    texts = [a.text for a in fig.layout.annotations]
    assert sum("Orleans, LA" in s for s in texts) == 1                          # no duplicate direct label
    assert any(f"חציון {median:.0%}" in s for s in texts)
    assert (pts.marker.cmin, pts.marker.cmax) == (-G.RATIO_LIMIT, G.RATIO_LIMIT)
    assert pts.hovertemplate == G.HOVER


def test_tables(t, default):
    cs, _, ss = default
    ct = G.county_table(cs.sort_values("federal", ascending=False))
    assert list(ct.columns[:4]) == ["מחוז", "מדינה", "מימון פדרלי (מיליון $)", "נזק משוער (מיליון $)"]
    assert len(ct) == len(cs) and ct.iloc[0]["מימון פדרלי (מיליון $)"] == round(cs.federal.max() / 1e6, 2)
    assert G.state_table(ss).iloc[0]["מדינה"] == "Puerto Rico (PR)"
    top = D.county_top_disasters(t, D.Filters(), ORLEANS)
    tt = G.top_disasters_table(top, cs.set_index("fips").damage[ORLEANS])
    assert len(tt) == 3 and tt.iloc[0]["שם"] == "HURRICANE KATRINA" and tt.iloc[0]["חלק מנזק המחוז"] == "96%"
    assert tt.iloc[0]["שנה"] == "2005"                                       # text: a number would show "2,005"


RENDER_CASES = {
    "defaults": ({}, {}),
    "covid, all years": (dict(years=(C.FIRST_YEAR, C.LAST_YEAR), include_covid=True), {}),
    "one group": (dict(groups=("Fire",)), {}),
    "incomplete years": (dict(years=(2024, 2026)), {}),
    "no money years": (dict(years=(1960, 1980)), {}),
    "FM only": (dict(decl_types=("FM",)), {}),
    "ratio map": ({}, {"map_measure": G.MEASURE_RATIO}),
    "brushed and searched": ({}, {"selected_fips": [ORLEANS, LOS_ANGELES], "county_search": ORLEANS}),
    "searched territory": ({}, {"county_search": SAN_JUAN}),
}


@pytest.mark.parametrize("kw, state", RENDER_CASES.values(), ids=RENDER_CASES.keys())
def test_render(kw, state):
    at = AppTest.from_string(SCRIPT.format(root=str(C.ROOT), kw=kw), default_timeout=180)
    for key, value in state.items():
        at.session_state[key] = value
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.header[0].value.startswith("לאן הולך הכסף הפדרלי")
    notes = " ".join(c.value for c in at.caption)
    if kw.get("years", (0, 2023))[1] < C.MONEY_FROM or kw.get("decl_types") == ("FM",):
        assert not at.get("plotly_chart") and len(at.info) == 1 and not at.selectbox
        return
    assert len(at.get("plotly_chart")) == 3 and not at.info
    assert at.radio(key="map_measure").value == state.get("map_measure", G.MEASURE_FEDERAL)
    assert ("2024" in notes) == (kw.get("years", (0, 0))[1] >= C.FUNDING_INCOMPLETE_FROM)
    assert len(at.metric) == (4 if "county_search" in state else 0)
    if "selected_fips" in state:
        assert any(m.value.startswith("**סומנו 2 מחוזות**") for m in at.markdown)
        assert not at.button(key="geo_clear_selection").disabled
    if state.get("county_search") == SAN_JUAN:
        assert "מחוץ להטלה של המפה" in notes


def test_scatter_points_small_and_translucent(default):
    cs, median, _ = default
    pts = G.scatter_figure(cs, median).data[1]
    assert pts.marker.size == G.SCATTER_SIZE <= 6 and pts.marker.opacity == G.SCATTER_OPACITY == 0.6


def test_map_is_base_plus_highlights(default, geo, labels):
    cs, median, _ = default
    base = G.map_base_figure(cs, median, geo, G.MEASURE_FEDERAL, labels)
    full = G.map_figure(cs, median, geo, G.MEASURE_FEDERAL, labels, selected=[ORLEANS], searched=ORLEANS)
    assert [tr.name for tr in base.data] == ["no-data", "data", "states"]
    assert [tr.name for tr in full.data] == ["no-data", "data", "states", "selected", "searched", "search-ring"]


def test_focus_state(default, geo, labels):
    """Every state on the map gets a centre inside its bounding box and a zoom that fits its size."""
    scale = {}
    for state in set(G.STATE_NAMES) - G.OFF_MAP:
        g = G.focus_state(G.go.Figure(), geo, labels, state).layout.geo
        assert -180 < g.center.lon < -66 and 18 < g.center.lat < 72, state
        scale[state] = g.projection.scale
    assert min(scale.values()) >= 1 and scale["NH"] > 5 > scale["TX"]


def test_county_search_moves_the_map(monkeypatch, labels):
    fake = {"county_search": ORLEANS, "map_state": None}
    monkeypatch.setattr(G.st, "session_state", fake)
    G._on_county_search(labels)
    assert fake["map_state"] == "LA"
    fake["county_search"] = None                       # clearing the search keeps the view
    G._on_county_search(labels)
    assert fake["map_state"] == "LA"
    fake["county_search"] = SAN_JUAN
    G._on_county_search(labels)
    assert fake["map_state"] is None
