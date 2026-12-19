"""Integration: the whole app (app.py + the four views) through one headless user session, the brushing callbacks
feeding the global filters, and the widget keys of the modules not colliding.

Run from the project root: python -m pytest tests/test_integration.py -q
"""
import json
import re

import streamlit
from streamlit.testing.v1 import AppTest

from dashboard import config as C
from dashboard.data import Filters, county_stats, load_counties_geojson, load_tables
from dashboard.views import geography, trends

HARRIS_TX, SAN_JUAN_PR = "48201", "72127"


def run(at, step):
    at.run()
    assert not at.exception, (step, [e.value for e in at.exception])
    return at


def charts(at):
    return [json.loads(c.proto.spec) for c in at.get("plotly_chart")]


def texts(at):
    return " ".join(e.value for kind in ("markdown", "caption", "info", "warning") for e in getattr(at, kind))


def all_charts(at, open_page, step):
    """Charts of the four view pages together; leaves the app on the last one, geography."""
    found = []
    for page in ("trends", "damage_types", "seasonality", "geography"):
        open_page(at, page)
        assert not at.exception, (step, page, [e.value for e in at.exception])
        found += charts(at)
    return found


def test_user_session(open_page):
    at = run(AppTest.from_file(str(C.ROOT / "app.py"), default_timeout=180), "defaults")
    assert len(all_charts(at, open_page, "defaults")) == 7 and len(at.metric) == 4

    at.toggle(key="include_covid").set_value(True)
    run(at, "covid")
    assert "כולל קורונה" in texts(at)
    for years in [(C.FIRST_YEAR, C.LAST_YEAR), (2024, 2026)]:
        at.slider(key="year_range").set_value(years)
        assert len(all_charts(at, open_page, years)) == 7 and sum(m.label.endswith("*") for m in at.metric) == 3
    at.multiselect(key="decl_types").set_value(["EM"])
    run(at, "EM only")
    at.multiselect(key="groups").set_value(["Flood"])
    run(at, "EM floods")
    at.multiselect(key="groups").set_value([])
    run(at, "no groups")
    assert len(at.warning) == 1 and not charts(at) and not at.metric

    at.button(key="reset_filters").click()
    run(at, "reset")
    assert at.slider(key="year_range").value == C.DEFAULT_YEARS and at.toggle(key="include_covid").value is False
    assert len(all_charts(at, open_page, "reset")) == 7

    at.radio(key="map_measure").set_value(geography.MEASURE_RATIO)
    run(at, "ratio map")
    assert "יחס מימון = מימון פדרלי" in texts(at)
    open_page(at, "damage_types")
    at.radio(key="damage_mode").set_value("אחוז מהנזק השנתי")
    run(at, "percent damage")
    damage = [c for c in charts(at) if c["layout"].get("uirevision") == "damage_types"]
    assert damage[0]["layout"]["yaxis"]["tickformat"] == ".0%"

    open_page(at, "geography")
    assert at.radio(key="map_measure").value == geography.MEASURE_RATIO        # choices survive a visit elsewhere
    at.selectbox(key="county_search").set_value(HARRIS_TX)
    run(at, "Harris")
    assert "כרטיס מחוז: Harris, TX" in texts(at)
    at.selectbox(key="county_search").set_value(SAN_JUAN_PR)
    run(at, "San Juan PR")
    assert "כרטיס מחוז: San Juan, PR" in texts(at) and "מחוץ להטלה של המפה" in texts(at)
    assert [s.key for s in at.selectbox] == ["county_search", "map_state"]     # one county search box on the page
    assert at.selectbox(key="map_state").value is None                         # off the map: no state to zoom to
    open_page(at, "home")
    open_page(at, "geography")
    assert at.selectbox(key="county_search").value == SAN_JUAN_PR

    at.session_state["selected_fips"] = [HARRIS_TX, "22071", "12086"]   # what the scatter callback stores
    run(at, "brushed")
    assert "סומנו 3 מחוזות" in texts(at)
    at.button(key="geo_clear_selection").click()
    run(at, "clear selection")
    assert at.session_state["selected_fips"] == [] and "עדיין לא סומנו מחוזות" in texts(at)

    at.button(key="reset_filters").click()
    run(at, "reset again")
    assert at.session_state["county_search"] is None and at.radio(key="map_measure").value == geography.MEASURE_RATIO
    assert at.selectbox(key="county_search").value is None


def test_brushing_callbacks_drive_the_page(monkeypatch, open_page):
    state = {"timeline_chart": {"selection": {"points": [{"x": 2005.2}, {"x": 2012}], "box": [], "lasso": []}},
             "county_scatter": {"selection": {"points": [{"customdata": [HARRIS_TX, "Harris, TX"]},
                                                         {"customdata": ["22071", "Orleans, LA"]}]}}}
    monkeypatch.setattr(streamlit, "session_state", state)
    trends._on_timeline_select()
    geography._on_scatter_select()
    assert state["year_range"] == (2005, 2012) and state["selected_fips"] == [HARRIS_TX, "22071"]
    monkeypatch.undo()

    at = AppTest.from_file(str(C.ROOT / "app.py"), default_timeout=180)
    at.session_state["year_range"] = state["year_range"]
    at.session_state["selected_fips"] = state["selected_fips"]
    open_page(at, "geography")
    assert not at.exception, [e.value for e in at.exception]
    assert at.slider(key="year_range").value == (2005, 2012) and "2005–2012" in texts(at)
    assert "סומנו 2 מחוזות" in texts(at)


def test_widget_keys_are_unique_across_modules():
    keys = []
    for path in [C.ROOT / "app.py", *sorted((C.ROOT / "dashboard" / "views").glob("*.py"))]:
        keys += re.findall(r'\bkey="([^"]+)"', path.read_text(encoding="utf-8"))
    assert len(keys) == len(set(keys)), sorted(keys)


def test_map_payload_stays_small():
    t, geo = load_tables(), load_counties_geojson()
    labels = dict(zip(t["county_lookup"].fips, t["county_lookup"].fips))
    for f in [Filters(), Filters(years=(C.FIRST_YEAR, C.LAST_YEAR), include_covid=True)]:
        cs = county_stats(t, f)
        for measure in (geography.MEASURE_FEDERAL, geography.MEASURE_RATIO):
            fig = geography.map_figure(cs, cs.attrs["median"], geo, measure, labels, cs.fips[:50], HARRIS_TX)
            assert len(fig.to_json()) / 1e6 < 4
