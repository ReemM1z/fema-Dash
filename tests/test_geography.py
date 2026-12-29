"""Tests for dashboard/views/geography.py (View 4): figure builders, click focus and render().

Run from the project root: python -m pytest tests/test_geography.py -q
"""
import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import config as C
from dashboard import data as D
from dashboard.views import geography as G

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
    return D.state_stats(t, D.Filters())


@pytest.fixture(scope="module")
def geo():
    return D.load_counties_geojson()


@pytest.fixture(scope="module")
def states(t):
    opts = D.county_options(t)
    return dict(zip(opts.fips, opts.label.str[-2:]))


def test_formatters():
    assert [G._pow10(k) for k in (3, 6, 8, 9, 10)] == ["$1K", "$1M", "$100M", "$1B", "$10B"]
    assert (G._pts(0.134), G._pts(-0.2), G._pts(0.004)) == ("+13", "-20", "0")
    assert G._rtl("א") == "\u202bא\u202c"


@pytest.mark.parametrize("measure", [G.MEASURE_FEDERAL, G.MEASURE_RATIO])
def test_map_paints_every_county_with_its_state(default, geo, states, measure):
    fig = G.map_figure(default, geo, measure, states)
    polys = [tr for tr in fig.data if tr.name in ("data", "no-data")]
    assert sum(len(tr.locations) for tr in polys) == len(geo["features"])
    data = next(tr for tr in polys if tr.name == "data")
    z = {}
    for c, v in zip(data.customdata, data.z):
        assert z.setdefault(c[0], v) == v                       # one colour per state
    assert all(tr.marker.line.width == 0 for tr in polys)       # no county borders
    assert all(tr.selected.marker.opacity == tr.unselected.marker.opacity == 1 for tr in polys)   # nor on a click


def test_state_bars(default):
    ss = default
    bar = G.state_bars_figure(ss).data[0]
    assert len(bar.y) == G.TOP_STATES and bar.y[-1] == "Puerto Rico (PR)"      # largest on top
    assert list(bar.x) == sorted(bar.x)
    assert list(bar.marker.color) == G._blues(bar.x) and bar.textposition == "outside"   # the map's blues, log
    assert bar.marker.color[-1] == G._blues([1, 2])[-1]                          # the largest is the darkest
    assert list(bar.text) == [C.fmt_money(v) for v in bar.x]
    assert "Statewide" in bar.hovertemplate and bar.hovertemplate.endswith("<extra></extra>")


def test_ratio_bars_show_the_map_measure(default):
    ss, median = G.with_ratio(default)
    bar = G.ratio_bars_figure(default).data[0]
    assert len(bar.y) == G.TOP_STATES and list(bar.x) == sorted(bar.x)               # largest on top
    assert sum(v > 0 for v in bar.x) == G.ABOVE_MEDIAN and bar.x[0] < 0 < bar.x[-1]
    by_state = ss.set_index("state").ratioVsMedian
    assert list(bar.x) == pytest.approx([by_state[c[2]] * 100 for c in bar.customdata])
    assert bar.x[-1] == pytest.approx(by_state.max() * 100) and bar.x[0] == pytest.approx(by_state.min() * 100)
    outside = ss.dropna(subset=["ratio"]).sort_values("ratio").state.iloc[25]
    bar = G.ratio_bars_figure(default, focus=outside).data[0]                         # a focused state is added in place
    i = [c[2] for c in bar.customdata].index(outside)
    assert len(bar.y) == G.TOP_STATES + 1 and bar.marker.line.width[i] == 2 and list(bar.x) == sorted(bar.x)


def test_albers_projection(geo):
    """The projected map is centred, fits US_SIZE, keeps area ratios, and has Alaska and Hawaii bottom left."""
    lo, hi = G._bbox(geo["features"])
    assert np.all(hi - lo <= G.US_SIZE) and np.all(np.abs(lo + hi) / 2 < 2)
    by_state = lambda code: G._bbox([ft for ft in geo["features"] if ft["id"][:2] == code])
    ak, hawaii, maine, wa = map(by_state, ["02", "15", "23", "53"])
    assert ak[1][0] < hawaii[1][0] < 0 and ak[1][1] < 0 and hawaii[1][1] < 0
    assert maine[0][0] > 15 and wa[1][0] < -10 and wa[0][1] > 5

    def area(code):
        rings = [np.array(r) for ft in geo["features"] if ft["id"][:2] == code for r in D.county_rings(ft)]
        return sum(abs(np.sum(r[:-1, 0] * r[1:, 1] - r[1:, 0] * r[:-1, 1])) / 2 for r in rings)
    assert abs(area("08") / area("56") - 103642 / 97093) < 0.03        # Colorado / Wyoming, sq. miles of land


def test_state_borders(geo):
    lon, lat = D.state_borders(geo)
    assert len(lon) == len(lat) and [v is None for v in lon] == [v is None for v in lat]
    assert 9000 < len(lon) < 20000


def test_state_bars_focus(default):
    ss = default
    bar = G.state_bars_figure(ss, focus="LA").data[0]                     # in the top 15: outlined, the rest fade
    i = list(bar.customdata[:, 2]).index("LA")
    assert len(bar.y) == G.TOP_STATES and bar.marker.line.width[i] == 2 and bar.marker.opacity[i] == 1
    assert sorted(set(bar.marker.opacity)) == [0.3, 1]
    ranked = list(ss[ss.federal > 0].state)
    outside = ranked[G.TOP_STATES + 3]
    bar = G.state_bars_figure(ss, focus=outside).data[0]                  # outside the top 15: an extra bottom row
    assert len(bar.y) == G.TOP_STATES + 1 and bar.customdata[0, 2] == outside
    assert bar.y[0].endswith(f"#{G.TOP_STATES + 4}") and bar.marker.line.width[0] == 2


def test_focus_zooms_and_fades_the_rest(default, geo, states):
    fig = G.focus_state(G.map_figure(default, geo, G.MEASURE_FEDERAL, states, "TX"), geo, states, "TX")
    assert fig.layout[G.MAP].zoom > G.US_ZOOM
    traces = {tr.name: tr for tr in fig.data}
    assert {c[0] for c in traces["data"].customdata} == {"TX"}
    assert "TX" not in {c[0] for c in traces["faded-data"].customdata}
    assert traces["faded-data"].showscale is False and traces["faded-data"].colorscale != traces["data"].colorscale


def test_clicks_write_the_focused_state(monkeypatch):
    fake = {"bars": {"selection": {"points": [{"customdata": ["$1B", "10%", "TX"]}]}},
            "map": {"selection": {"points": [{"customdata": ["LA", "Louisiana (LA)"]}]}}}
    monkeypatch.setattr(G.st, "session_state", fake)
    G._focus_from_click("bars", 2)
    assert fake["map_state"] == "TX" and fake["geo_click"] == 1
    G._focus_from_click("map", 0)
    assert fake["map_state"] == "LA"
    fake["bars"]["selection"]["points"] = [{"customdata": ["$1B", "10%", "PR"]}]
    G._focus_from_click("bars", 2)                          # a territory is off the map: whole map
    assert fake["map_state"] is None


def test_county_scatter(t):
    cs = D.county_stats(t, D.Filters())
    valid = cs.dropna(subset=["fundingRatio"])
    fig = G.county_figure(cs)
    assert [tr.name for tr in fig.data] == ["counties"] and len(fig.data[0].x) == len(valid)
    assert fig.data[0].customdata[0][0] == valid.fips.iloc[0]                       # what the click reads
    fig = G.county_figure(cs, "TX", "25023")
    dots = {tr.name: tr for tr in fig.data}
    assert len(dots["counties"].x) == (valid.state == "TX").sum() and len(dots["counties"].x) + len(dots["rest"].x) == len(valid)
    assert len(dots["chosen"].x) == 1 and any("Plymouth" in a.text for a in fig.layout.annotations)
    assert not G.county_figure(cs.iloc[:0]).data                                    # an empty selection does not fail


def test_county_note(t):
    cs = D.county_stats(t, D.Filters())
    row = cs.set_index("fips").loc["25023"]
    note = G.county_note(cs, "25023", "Plymouth, MA")
    assert f"{row.fundingRatio:.0%} מנזק" in note and C.fmt_money(row.damage).replace("$", "\\$") in note
    assert "המחוזות עם נזק מוערך דומה" in note
    assert "אין מספיק מחוזות" in G.county_note(cs, cs.loc[cs.damage.idxmax(), "fips"], "x")     # nothing is as large
    no_share = cs[cs.fundingRatio.isna()].fips.iloc[0]
    assert "אין לו חלק פדרלי" in G.county_note(cs, no_share, "x")


def test_click_picks_a_county(monkeypatch):
    fake = {"s": {"selection": {"points": [{"customdata": ["25023", "Plymouth, MA"]}]}}}
    monkeypatch.setattr(G.st, "session_state", fake)
    G._county_from_click("s")
    assert fake["county_pick"] == "25023" and fake["county_click"] == 1
    fake["s"]["selection"]["points"] = []
    G._county_from_click("s")                                                       # an empty click keeps the choice
    assert fake["county_pick"] == "25023"


def test_reset_clears_the_focused_state(monkeypatch):
    fake = {"map_state": "TX", "county_pick": "48201"}
    monkeypatch.setattr(G.st, "session_state", fake)
    G._clear_focus()
    assert fake == {"map_state": None, "county_pick": "48201"}


def test_state_parties(t):
    codes = [c for group in C.STATE_PARTY.values() for c in group]
    assert len(codes) == len(set(codes)) == 51 and not set(codes) & G.OFF_MAP and set(codes) <= set(G.STATE_NAMES)
    assert {y: C.PRESIDENT_PARTY[y] for y in (1999, 2001, 2008, 2009, 2016, 2017, 2020, 2021, 2024, 2025)} == {
        1999: "D", 2001: "R", 2008: "R", 2009: "D", 2016: "D", 2017: "R", 2020: "R", 2021: "D", 2024: "D", 2025: "R"}


def test_party_money(t, default):
    pm = D.party_money(t, D.Filters())
    assert len(pm) == 6 and pm.groupby("president").nYears.first().to_dict() == {"D": 13, "R": 12}
    voters = default[~default.state.isin(G.OFF_MAP)]
    assert pm.federal.sum() == pytest.approx(voters.federal.sum())                  # nothing lost but the territories
    assert (pm.perYear * pm.nYears).sum() == pytest.approx(pm.federal.sum())
    assert set(D.party_money(t, D.Filters(years=(2009, 2016))).president) == {"D"}  # one party only: no empty bars
    fig = G.party_figure(pm, "perYear", "x", G._money)
    assert len(fig.data) == 2 and [tr.marker.color for tr in fig.data] == [C.PARTY_COLORS["D"], C.PARTY_COLORS["R"]]


RENDER_CASES = {
    "defaults": ({}, {}),
    "covid, all years": (dict(years=(C.FIRST_YEAR, C.LAST_YEAR), include_covid=True), {}),
    "one group": (dict(groups=("Fire",)), {}),
    "incomplete years": (dict(years=(2024, 2026)), {}),
    "no money years": (dict(years=(1960, 1980)), {}),
    "FM only": (dict(decl_types=("FM",)), {}),
    "ratio map": ({}, {"map_measure": G.MEASURE_RATIO}),
    "focused": ({}, {"map_state": "LA"}),
    "county": ({}, {"map_state": "MA", "county_pick": "25023"}),
    "one president": (dict(years=(2009, 2016)), {}),
}


@pytest.mark.parametrize("kw, state", RENDER_CASES.values(), ids=RENDER_CASES.keys())
def test_render(kw, state):
    at = AppTest.from_string(SCRIPT.format(root=str(C.ROOT), kw=kw), default_timeout=180)
    for key, value in state.items():
        at.session_state[key] = value
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    if kw.get("years", (0, 2023))[1] < C.MONEY_FROM or kw.get("decl_types") == ("FM",):
        assert not at.get("plotly_chart") and len(at.info) == 1 and not at.selectbox
        return
    assert len(at.get("plotly_chart")) == 5 and not at.info
    assert any("ולכן אין למה להשוות" in c.value for c in at.caption) == (kw.get("years") == (2009, 2016))
    assert any("Plymouth, MA:" in m.value for m in at.markdown) == ("county_pick" in state)
    ratio = state.get("map_measure") == G.MEASURE_RATIO
    assert any("החלק הפדרלי הגבוה ביותר" in c.value for c in at.caption) == ratio
