"""Integration: the whole app (app.py + the four views) through one headless user session, the brushing callbacks
feeding the global filters, and the widget keys of the modules not colliding.

Run from the project root: python -m pytest tests/test_integration.py -q
"""
import json
import re

import streamlit
from streamlit.testing.v1 import AppTest

from dashboard import config as C
from dashboard.data import Filters, county_options, load_counties_geojson, load_tables, state_stats
from dashboard.views import geography, trends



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
    assert len(all_charts(at, open_page, "defaults")) == 11 and not at.metric

    at.toggle(key="include_covid").set_value(True)
    run(at, "covid")
    assert at.toggle(key="include_covid").value is True     # the selection caption is on the opening page only
    for years in [(C.FIRST_YEAR, C.LAST_YEAR), (2024, 2026)]:
        at.slider(key="year_range").set_value(years)
        assert len(all_charts(at, open_page, years)) == 11 and not at.metric
    at.button_group(key="decl_types").set_value(["EM"])
    run(at, "EM only")
    at.button_group(key="groups").set_value(["Flood"])
    run(at, "EM floods")
    at.button_group(key="groups").set_value([])
    run(at, "no groups")
    assert len(at.warning) == 1 and not charts(at) and not at.metric

    at.button(key="reset_filters").click()
    run(at, "reset")
    assert at.slider(key="year_range").value == C.DEFAULT_YEARS and at.toggle(key="include_covid").value is False
    assert len(all_charts(at, open_page, "reset")) == 11

    at.radio(key="map_measure").set_value(geography.MEASURE_RATIO)
    run(at, "ratio map")
    open_page(at, "damage_types")
    at.radio(key="damage_mode").set_value("אחוז מהנזק השנתי המוערך")
    run(at, "percent damage")
    assert at.radio(key="damage_mode").value == "אחוז מהנזק השנתי המוערך" and len(at.get("plotly_chart")) == 2

    open_page(at, "geography")
    assert at.radio(key="map_measure").value == geography.MEASURE_RATIO        # choices survive a visit elsewhere
    at.selectbox(key="map_state").set_value("TX")
    at.selectbox(key="county_pick").set_value("48201")
    run(at, "Texas")
    open_page(at, "home")
    open_page(at, "geography")
    assert at.selectbox(key="map_state").value == "TX" and at.selectbox(key="county_pick").value == "48201"
    at.button(key="reset_filters").click()
    run(at, "reset again")
    assert at.selectbox(key="map_state").value is None and at.selectbox(key="county_pick").value is None and at.radio(key="map_measure").value == geography.MEASURE_RATIO


def test_brushing_callbacks_drive_the_page(monkeypatch, open_page):
    state = {"timeline_chart": {"selection": {"points": [{"x": 2005.2}, {"x": 2012}], "box": [], "lasso": []}},
             "bars": {"selection": {"points": [{"customdata": ["$1B", "10%", "TX"]}]}}}
    monkeypatch.setattr(streamlit, "session_state", state)
    trends._on_timeline_select()
    geography._focus_from_click("bars", 2)
    assert state["year_range"] == (2005, 2012) and state["map_state"] == "TX"
    monkeypatch.undo()

    at = AppTest.from_file(str(C.ROOT / "app.py"), default_timeout=180)
    at.session_state["year_range"] = state["year_range"]
    at.session_state["map_state"] = state["map_state"]
    open_page(at, "geography")
    assert not at.exception, [e.value for e in at.exception]
    assert at.slider(key="year_range").value == (2005, 2012) and at.selectbox(key="map_state").value == "TX"


def test_widget_keys_are_unique_across_modules():
    keys = []
    for path in [C.ROOT / "app.py", *sorted((C.ROOT / "dashboard" / "views").glob("*.py"))]:
        keys += re.findall(r'\bkey="([^"]+)"', path.read_text(encoding="utf-8"))
    assert len(keys) == len(set(keys)), sorted(keys)


def test_map_payload_stays_small():
    t, geo = load_tables(), load_counties_geojson()
    opts = county_options(t)
    states = dict(zip(opts.fips, opts.label.str[-2:]))
    for f in [Filters(), Filters(years=(C.FIRST_YEAR, C.LAST_YEAR), include_covid=True)]:
        for measure in (geography.MEASURE_FEDERAL, geography.MEASURE_RATIO):
            assert len(geography.map_figure(state_stats(t, f), geo, measure, states).to_json()) / 1e6 < 4
