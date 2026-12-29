"""Tests for app.py (the shell): header, sidebar filters, KPIs and reset, headless through AppTest; plus full-app runs
over edge filters once the four view modules exist.

Run from the project root: python -m pytest tests/test_app.py -q
"""
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import config as C
from dashboard import data as D
from dashboard.data import Filters

VIEWS = ["trends", "damage_types", "seasonality", "geography"]
VIEWS_READY = all((C.ROOT / "dashboard" / "views" / f"{v}.py").exists() for v in VIEWS)
MONEY_LABELS = ("נזק מוערך", "מימון פדרלי", "שיעור המימון הפדרלי")


def shell_page():
    """Header + sidebar + KPIs, without the views. AppTest runs this as its own script, hence the local imports."""
    import streamlit as st

    import app
    from dashboard.data import load_tables

    app.render_header()
    f = app.sidebar_filters()
    st.session_state["_filters"] = f
    if f is not None:
        app.render_kpis(load_tables(), f)


@pytest.fixture
def at():
    at = AppTest.from_function(shell_page, default_timeout=120)
    at.run()
    assert not at.exception
    return at


def metric(at, prefix):
    (value,) = [m.value for m in at.metric if m.label.startswith(prefix)]
    return value


def kpi_note(at):
    """The caption under the KPIs: the selection in words plus its caveats."""
    (value,) = [c.value for c in at.main.caption if c.value.startswith("הבחירה:")]
    return value


APP_DEFAULT = Filters(real_dollars=True)   # the app shows real (CPI-adjusted) dollars by default


def test_defaults_and_kpis(at):
    assert at.session_state["_filters"] == APP_DEFAULT
    assert at.slider(key="year_range").value == C.DEFAULT_YEARS
    assert at.toggle(key="include_covid").value is False and at.toggle(key="real_dollars").value is True
    assert at.button_group(key="decl_types").value == C.DECL_TYPES
    assert at.button_group(key="groups").value == C.FILTER_GROUPS
    assert at.session_state["map_state"] is None
    k = D.kpis(D.load_tables(), APP_DEFAULT)
    assert len(at.metric) == 4 and all(m.help for m in at.metric)
    assert metric(at, "הכרזות") == f"{k['n_declarations']:,}"
    assert metric(at, "נזק מוערך") == C.fmt_money(k["damage"])
    assert metric(at, "מימון פדרלי") == C.fmt_money(k["federal"])
    assert metric(at, "שיעור") == f"{k['federal_share']:.0%}"
    assert not any(m.label.endswith("*") for m in at.metric)  # 1999-2023 has no incomplete years
    assert "1999–2023" in kpi_note(at) and "בלי קורונה" in kpi_note(at) and f"מחירי {C.CPI_BASE_YEAR}" in kpi_note(at)


def test_covid_toggle_adds_declarations(at):
    before = int(metric(at, "הכרזות").replace(",", ""))
    at.toggle(key="include_covid").set_value(True).run()
    assert not at.exception
    assert at.session_state["_filters"].include_covid is True
    assert int(metric(at, "הכרזות").replace(",", "")) > before
    assert "כולל קורונה" in kpi_note(at)


def test_year_range_marks_missing_and_incomplete_money(at):
    at.slider(key="year_range").set_value((1990, 2026)).run()
    assert not at.exception
    assert at.session_state["_filters"].years == (1990, 2026)
    assert [m.label.endswith(" *") for m in at.metric].count(True) == 3
    assert all(metric(at, label) for label in MONEY_LABELS)
    note = kpi_note(at)
    assert "מתחילים ב-1999" in note and "2024" in note


@pytest.mark.parametrize("widget, key, value", [("button_group", "decl_types", ["FM"]),
                                                ("slider", "year_range", (C.FIRST_YEAR, 1990))])
def test_no_money_shows_dash_and_one_note(at, widget, key, value):
    getattr(at, widget)(key=key).set_value(value).run()
    assert not at.exception
    assert [metric(at, label) for label in MONEY_LABELS] == ["—"] * 3
    note = kpi_note(at)
    assert "אין נתוני מימון" in note and "הסכומים מתחילים" not in note


def test_filters_keep_canonical_order(at):
    at.button_group(key="decl_types").set_value(["FM", "DR"])
    at.button_group(key="groups").set_value(["Flood", "Fire"]).run()
    f = at.session_state["_filters"]
    assert f.decl_types == ("DR", "FM") and f.groups == ("Biological", "Fire", "Flood")


def test_empty_groups_warns_and_skips_kpis(at):
    at.button_group(key="groups").set_value([]).run()
    assert not at.exception
    assert at.session_state["_filters"] is None
    assert len(at.warning) == 1 and not at.metric


def test_only_the_switch_controls_covid(at):
    def declarations():
        return next(m.value for m in at.metric if m.label == "הכרזות")
    pills = at.button_group(key="groups")
    assert not any("קורונה" in o for o in pills.options) and len(pills.options) == len(C.GROUP_ORDER) - 1
    pills.set_value(["Flood"]).run()
    t, flood = D.load_tables(), D.Filters(groups=("Flood",), real_dollars=True)
    assert declarations() == f"{D.kpis(t, flood)['n_declarations']:,}"                # no COVID while the switch is off
    assert any("שיטפון · בלי קורונה" in c.value for c in at.caption)
    at.toggle(key="include_covid").set_value(True).run()
    both = D.Filters(groups=("Flood", "Biological"), include_covid=True, real_dollars=True)
    assert declarations() == f"{D.kpis(t, both)['n_declarations']:,}"
    assert any("שיטפון · כולל קורונה" in c.value for c in at.caption)


def test_filters_round_trip_through_the_url():
    import app
    defaults = {k: app.DEFAULTS[k] for k in ("year_range", "include_covid", "real_dollars", "decl_types", "groups")}
    assert app.state_to_params(defaults) == {}                       # a clean URL at the defaults
    state = dict(defaults, year_range=(2005, 2012), include_covid=True, real_dollars=False,
                 decl_types=["DR"], groups=["Fire", "Flood"])
    params = app.state_to_params(state)
    assert params == {"years": "2005-2012", "covid": "1", "nominal": "1", "decl_types": "DR", "groups": "Fire,Flood"}
    assert app.params_to_state(params) == state


@pytest.mark.parametrize("params", [{"years": "2012-2005"}, {"years": "1900-2000"}, {"years": "abc"},
                                    {"years": "2005"}, {"covid": "yes"}, {"nominal": "0"}])
def test_malformed_url_keeps_the_defaults(params):
    import app
    assert app.params_to_state(params) == {}


def test_url_drops_unknown_types():
    import app
    assert app.params_to_state({"decl_types": "XX,EM,DR", "groups": "Nope"}) == {"decl_types": ["DR", "EM"],
                                                                                  "groups": []}


def test_reset_restores_defaults_and_clears_brushing(at):
    at.slider(key="year_range").set_value((1960, 1970))
    at.toggle(key="include_covid").set_value(True)
    at.toggle(key="real_dollars").set_value(False)
    at.button_group(key="decl_types").set_value(["FM"])
    at.button_group(key="groups").set_value([]).run()
    at.session_state["map_state"] = "LA"
    at.button(key="reset_filters").click().run()
    assert not at.exception
    assert at.session_state["_filters"] == APP_DEFAULT
    assert at.slider(key="year_range").value == C.DEFAULT_YEARS
    assert at.button_group(key="groups").value == C.FILTER_GROUPS
    assert at.session_state["map_state"] is None
    assert len(at.metric) == 4 and not at.warning


def test_filters_survive_a_page_change():
    at = AppTest.from_file(str(C.ROOT / "app.py"), default_timeout=180).run()
    at.slider(key="year_range").set_value((2005, 2012))
    at.toggle(key="include_covid").set_value(True)
    at.toggle(key="real_dollars").set_value(False)
    at.button_group(key="decl_types").set_value(["DR"])
    at.button_group(key="groups").set_value(["Fire", "Flood"]).run()
    for title, header in (("עונתיות", "seasonality"), ("סוגי אסון", "damage_types")):
        at.button_group(key=C.NAV_KEY).set_value(title).run()   # a click on a page pill
        assert not at.exception, [e.value for e in at.exception]
        assert [h.value for h in at.main.header] == [C.PAGE_TITLES[header]]
        assert at.slider(key="year_range").value == (2005, 2012)
        assert at.toggle(key="include_covid").value is True and at.toggle(key="real_dollars").value is False
        assert at.button_group(key="decl_types").value == ["DR"]
        assert at.button_group(key="groups").value == ["Fire", "Flood"]


# Full page, views included. Session state is preset before the first run, as a callback or a widget would set it.
FULL_APP_CASES = {
    "defaults": {},
    "covid and all years": {"include_covid": True, "year_range": (C.FIRST_YEAR, C.LAST_YEAR)},
    "FM only, no money": {"decl_types": ["FM"]},
    "before 1999, no money": {"year_range": (C.FIRST_YEAR, 1990)},
    "one group, one partial year": {"groups": ["Fire"], "year_range": (C.LAST_YEAR, C.LAST_YEAR)},
    "focused state": {"map_state": "LA"},
    "no groups": {"groups": []},
}
CHARTS = {"home": 0, "trends": 2, "damage_types": 2, "seasonality": 2, "geography": 2, "central": 3}  # with the default filters


@pytest.mark.skipif(not VIEWS_READY, reason="the four view modules are not written yet")
@pytest.mark.parametrize("state", FULL_APP_CASES.values(), ids=FULL_APP_CASES.keys())
@pytest.mark.parametrize("page", CHARTS)
def test_full_app_runs(state, page, open_page):
    at = AppTest.from_file(str(C.ROOT / "app.py"), default_timeout=180)
    for key, value in state.items():
        at.session_state[key] = value
    open_page(at, page)
    assert not at.exception, [e.value for e in at.exception]
    if not state:
        assert len(at.get("plotly_chart")) == CHARTS[page]
        assert len(at.metric) == (4 if page == "home" else 0)    # the KPI row is on the opening page only
        titles = [x.value for x in at.main.header]
        assert titles == ([] if page == "home" else [C.PAGE_TITLES[page]])
        assert [x.value[:6] for x in at.title] == (["אסונות"] if page == "home" else [])
