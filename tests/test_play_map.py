"""Tests for dashboard/views/play_map.py: every frame shows the year's data, the layout parts, and the state history.

Run from the project root: python -m pytest tests/test_play_map.py -q
"""
import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import config as C
from dashboard import data as D
from dashboard.views import play_map as P

SCRIPT = """
import sys
sys.path.insert(0, {root!r})
from dashboard.data import Filters, load_tables
from dashboard.views.play_map import render
render(load_tables(), Filters(**{kw!r}))
"""


@pytest.fixture(scope="module")
def t():
    return D.load_tables()


@pytest.fixture(scope="module")
def fig(t):
    return P.play_figure(D.state_by_year(t, D.Filters()), *P._states_geojson(t))


def test_state_by_year_adds_up(t):
    f = D.Filters(years=(2005, 2006))                                   # the years filter is ignored
    sy = D.state_by_year(t, f)
    assert sy.groupby("year").nDeclarations.sum().to_dict() == {
        r.year: r.total for r in D.yearly_declarations(t, f).itertuples() if r.total}
    money = D.yearly_money(t, f).set_index("year").damage
    np.testing.assert_allclose(sy.groupby("year").damage.sum().reindex(money.index, fill_value=0), money)
    assert (sy[sy.year < C.MONEY_FROM].damage == 0).all()


def test_every_state_has_a_place(t):
    geojson, middle = P._states_geojson(t)
    on_map = {ft["id"] for ft in geojson["features"]}
    assert len(on_map) == 51 and on_map == set(middle)
    assert set(D.state_by_year(t, D.Filters()).state) <= on_map | {"PR", "VI"} | set(P.PACIFIC)


def test_frames_carry_each_year(t, fig):
    sy = D.state_by_year(t, D.Filters())
    assert [fr.name for fr in fig.frames] == [str(y) for y in range(C.FIRST_YEAR, P.LAST_PLAYED + 1)]
    assert [s.label for s in fig.layout.sliders[0].steps] == [fr.name for fr in fig.frames]
    top = max(max(fr.data[3].marker.size) for fr in fig.frames)
    assert top == pytest.approx(P.MAX_D)
    for year in (1953, 1998, 2005, 2017):
        fr = next(fr for fr in fig.frames if fr.name == str(year))
        d = sy[sy.year == year]
        count = {c[0]: int(c[2].replace(",", "")) for c in fr.data[3].customdata}
        assert sum(count.values()) == d.nDeclarations.sum()             # no territory is lost
        steps = dict(zip([c[0] for c in fr.data[0].customdata], fr.data[0].z))
        assert all(P.BINS[z][0] <= count[s] and (z + 1 == len(P.BINS) or count[s] < P.BINS[z + 1][0]) for s, z in steps.items())
        with_damage = {c[0] for c, size in zip(fr.data[3].customdata, fr.data[3].marker.size) if size > 0}
        assert with_damage == {("PAC" if s in P.PACIFIC else s) for s in d[d.damage > 0].state}
        assert f"<b>{year}</b>" in fr.layout.title.text and (year >= C.MONEY_FROM) == ("$" in fr.layout.title.text)


def test_opens_on_open_year_and_traces_line_up(fig):
    opened = next(fr for fr in fig.frames if fr.name == str(P.OPEN_YEAR))
    assert fig.frames[fig.layout.sliders[0].active].name == str(P.OPEN_YEAR) and fig.layout.title.text == opened.layout.title.text
    for i, data in zip(opened.traces, opened.data):                     # a frame updates the trace that it was made for
        assert fig.data[i].type == data.type
        same = "z" if "choropleth" in data.type else "marker"
        assert np.array_equal(fig.data[i][same]["size"] if same == "marker" else fig.data[i].z, data[same]["size"] if same == "marker" else data.z)


def test_circle_area_is_the_damage():
    top = 70e9
    assert P.diameter(top, top) == P.MAX_D and P.diameter(top / 4, top) == pytest.approx(P.MAX_D / 2)
    assert P.diameter(0, top) == 0 and P.diameter(1e4, top) == P.MIN_D


def test_the_figure_is_the_same_object_on_a_rerun(t):
    """Streamlit resets the year and the zoom when the chart's JSON changes in any way, also in the order of its fields."""
    f = D.Filters()
    assert P._cached_figure(f, t) is P._cached_figure(f, t)
    assert len(P._cached_figure(f, t).to_json()) / 1e6 < 4


@pytest.mark.parametrize("kw", [
    {}, dict(include_covid=True, real_dollars=True), dict(decl_types=("FM",)), dict(groups=("Geologic",), years=(2026, 2026)), dict(groups=("Biological",)),
])
def test_render(kw):
    at = AppTest.from_string(SCRIPT.format(root=str(C.ROOT), kw=kw)).run(timeout=180)
    assert not at.exception and len(at.get("plotly_chart")) == 1
    box = at.selectbox(key="play_state")
    if box.options:
        for option in (box.options[0], box.options[-1]):
            box.select(option).run(timeout=180)
            assert not at.exception and len(at.get("plotly_chart")) == 2


def test_numbers_of_the_story(t):
    """California has the most declarations but is 7th in damage; Puerto Rico is the opposite."""
    sy = D.state_by_year(t, D.Filters(real_dollars=True))
    total = sy[sy.year.between(C.MONEY_FROM, P.LAST_PLAYED)].groupby("state")[["nDeclarations", "damage"]].sum()
    rank = total.rank(ascending=False, method="min")
    assert (total.nDeclarations["CA"], rank.nDeclarations["CA"], rank.damage["CA"]) == (298, 1, 7)
    assert (total.nDeclarations["PR"], rank.damage["PR"]) == (28, 1)
