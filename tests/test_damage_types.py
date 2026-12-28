"""Tests for dashboard/views/damage_types.py (View 2, T2): figure contract, circle labels, table, render() on edge filters.

Run from the project root: python -m pytest tests/test_damage_types.py -q
"""
from itertools import combinations

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import config
from dashboard.data import Filters, big_damage, damage_by_group_state_year, damage_by_year_group, load_tables
from dashboard.views import damage_types as D

ALL_COVID = dict(years=(config.FIRST_YEAR, config.LAST_YEAR), include_covid=True)
SCRIPT = """
import sys
sys.path.insert(0, {root!r})
from dashboard.data import Filters, load_tables
from dashboard.views.damage_types import render
render(load_tables(), Filters(**{kw!r}))
"""


@pytest.fixture(scope="module")
def t():
    return load_tables()


def frame(t, **kw):
    return damage_by_year_group(t, Filters(**kw))


def rows(fig):
    """The disaster-type rows; the last trace is the size key."""
    assert fig.data[-1].uid == "size key"
    return fig.data[:-1]


def labels(fig):
    """(year, group) of every labelled circle."""
    return {(x, tr.uid) for tr in rows(fig) for x, text in zip(tr.x, tr.text) if text}


def synthetic(totals, groups=("Hurricane/Tropical", "Flood")):
    """year -> $B, all of it in the first group; the other groups get zeros (they still count as shown groups)."""
    return pd.DataFrame([(y, g, v * 1e9 if g == groups[0] else 0.0) for y, v in totals.items() for g in groups],
                        columns=["year", "disasterGroup", "damage"])


def test_default_figure(t):
    df = frame(t)
    fig = D.damage_figure(df)
    groups = D.rows_by_damage(df)
    assert groups == ["Hurricane/Tropical", "Severe Storm", "Fire", "Flood", "Winter", "Geologic", "Other"]
    assert [tr.uid for tr in rows(fig)] == groups
    assert list(fig.layout.yaxis.categoryarray) == [config.GROUP_LABELS[g] for g in groups]
    assert list(fig.layout.yaxis.range) == [len(groups) - 0.5, -0.5]    # most damage on top
    for tr, g in zip(rows(fig), groups):
        d = df[(df.disasterGroup == g) & (df.damage > 0)]
        assert set(tr.y) == {config.GROUP_LABELS[g]} and sorted(tr.x) == d.year.tolist()    # no circle for $0
        sizes = [D.diameter(v, df.damage.max()) for v in sorted(d.damage, reverse=True)]
        assert list(tr.marker.size) == pytest.approx(sizes) and tr.marker.opacity == 1    # small ones on top
        assert set(tr.marker.color) == {config.GROUP_COLORS[g]}         # nothing tinted before 2024
        assert tr.hovertemplate.endswith("<extra></extra>")
    assert max(max(tr.marker.size) for tr in rows(fig)) == pytest.approx(D.MAX_D) and D.MAX_D + D.LABEL_PX <= D.ROW_PX
    assert fig.layout.showlegend is False and fig.layout.xaxis.dtick == 2 and len(fig.layout.annotations) == 1    # the key title
    hurricane = "Hurricane/Tropical"
    assert {(2017, hurricane), (2005, hurricane), (2012, hurricane)} <= labels(fig)
    assert {g for _, g in labels(fig)} == set(groups)                   # the peak year of every type is named
    top = df.damage.max()
    assert f"2017<br><b>{config.fmt_money(top)}</b>" in fig.data[0].text


def test_zoom_stops_at_the_full_view(t):
    """The zoom-out button leads back to the whole chart and no further."""
    fig = D.damage_figure(frame(t))
    (y0, y1), (x0, x1) = fig.layout.yaxis.range, fig.layout.xaxis.range
    assert (fig.layout.yaxis.maxallowed, fig.layout.yaxis.minallowed) == (y0, y1)
    assert (fig.layout.xaxis.minallowed, fig.layout.xaxis.maxallowed) == (x0, x1)
    assert D.ZOOM_BUTTONS["displayModeBar"] is True and not {"zoomOut2d", "resetScale2d"} & set(D.ZOOM_BUTTONS["modeBarButtonsToRemove"])


def test_big_circles_name_their_event_in_the_tooltip(t):
    for real in (True, False):
        f = Filters(years=(1999, 2026), include_covid=True, real_dollars=real)
        df, big = damage_by_year_group(t, f), big_damage(t, f)
        fig = D.damage_figure(df, big=big)
        explained = {(x, tr.uid) for tr in rows(fig) for x, c in zip(tr.x, tr.customdata) if c[4]}
        large = {(r.year, r.disasterGroup) for r in df.itertuples() if r.damage >= big}
        assert explained == large and (2001, "Fire") in large               # every circle from Fire 2001 up, no other
    f = Filters(real_dollars=True)
    fig = D.damage_figure(damage_by_year_group(t, f), big=big_damage(t, f))
    text = next(s for x, s in zip(fig.data[0].x, fig.data[0].text) if x == 2005)
    assert text == "2005<br><b>$45.8B</b>"                                  # the name is not repeated over the circle
    assert big_damage(t, Filters(groups=("Flood",), years=(2010, 2012))) == big_damage(t, Filters())


def test_rows_follow_the_filter_and_other_stays_last(t):
    assert D.rows_by_damage(frame(t, **ALL_COVID)) == config.GROUP_ORDER          # the pills match this chart
    df = synthetic({2005: 9}, groups=("Other", "Flood", "Fire"))
    df.loc[df.disasterGroup == "Fire", "damage"] = 1e9
    assert D.rows_by_damage(df) == ["Fire", "Flood", "Other"]                   # even when it is the largest


def test_percent_mode_sizes_are_shares_of_the_year(t):
    fig = D.damage_figure(frame(t, **ALL_COVID), percent=True)
    area = pd.concat([pd.Series(tr.marker.size, index=tr.x) for tr in rows(fig)]) ** 2 / D.MAX_D_SHARE ** 2
    total = area.groupby(level=0).sum()
    assert total.between(1 - 1e-9, 1.05).all()                          # areas add up to 100% (a bit over: MIN_D)
    assert not labels(fig) and list(fig.data[-1].text) == ["100%", "50%", "25%", "10%"]


def test_sizes_and_key():
    top = 110e9
    assert D.diameter(top, top) == D.MAX_D and D.diameter(1e6, top) == D.MIN_D
    assert D.diameter(568e6, top) > 2.5 * D.diameter(11e6, top)         # the small damages can be told apart
    assert D.diameter(top, top) > 2 * D.diameter(5e9, top)              # ... and the jumps still stand out
    assert D.size_key(top)[1] == ["$100B", "$10B", "$1B", "$100M"]
    assert D.size_key(132e6)[1] == ["$100M", "$10M", "$1M", "$100K"]


def test_incomplete_years_are_tinted_and_noted(t):
    fig = D.damage_figure(frame(t, years=(2020, 2026)))
    for tr in rows(fig):
        color = config.GROUP_COLORS[tr.uid]
        assert list(tr.marker.color) == [D.tint(color) if y >= config.FUNDING_INCOMPLETE_FROM else color for y in tr.x]
    assert [a.text for a in fig.layout.annotations][1:] == ["מימון חלקי: 2024-2026"]
    note = {x: c[3] for tr in rows(fig) for x, c in zip(tr.x, tr.customdata)}
    assert (note[2023], note[2024], note[2026]) == ("", "<br>מימון חלקי", "<br>שנה חלקית, מימון חלקי")
    assert fig.layout.xaxis.dtick == 1


def test_tint():
    assert D.tint("#257de0") == "#a8cbf3"                               # 40% over white
    assert (D.tint("#257de0", 1), D.tint("#257de0", 0)) == ("#257de0", "#ffffff")


def test_peak_cells():
    def cells(df, **kw):
        return [(df.year[i], df.disasterGroup[i]) for i in D.peak_cells(df, **kw)]
    df = synthetic({2000: 1, 2004: 50, 2005: 30, 2009: 10})
    h = "Hurricane/Tropical"
    assert cells(df) == [(2004, h), (2009, h)]                          # 2005's label would cover 2004's
    df.loc[(df.year == 2005) & (df.disasterGroup == "Flood"), "damage"] = 1e6
    assert cells(df) == [(2004, h), (2009, h), (2005, "Flood")]         # every type's largest, however small
    assert cells(synthetic({2000: 0, 2001: 0})) == []


# ---------- the treemap ----------

TREEMAP_CASES = [{}, ALL_COVID, dict(real_dollars=True), dict(years=(2005, 2005)), dict(years=(2024, 2026)), dict(decl_types=("EM",)),
                 dict(groups=("Flood", "Winter"), real_dollars=True), dict(groups=("Geologic",)), dict(years=(1990, 2000))]


def tiles(t, **kw):
    """(damage_by_group_state_year, the treemap's nodes by id with type, state, year and the real damage of the year tiles)."""
    d = damage_by_group_state_year(t, Filters(**kw))
    tr = D.treemap_figure(d).data[0]
    n = pd.DataFrame(dict(id=tr.ids, parent=tr.parents, value=tr["values"], text=tr.text, hover=tr.hovertext, label=tr.labels)).set_index("id")
    assert n.index.is_unique and set(n.parent) - {""} <= set(n.index)
    leaf = d.assign(id=d.disasterGroup + "/" + d.state + "/" + d.year.astype(str)).set_index("id")
    assert set(leaf.index) == set(n.index[n.value > 0])                  # only the years carry a value
    return d, n, leaf.join(n[["value", "parent", "hover"]])


@pytest.mark.parametrize("kw", TREEMAP_CASES)
def test_treemap_adds_up_to_the_circles(t, kw):
    d, n, _ = tiles(t, **kw)
    circles = frame(t, **kw)
    assert d.damage.sum() == pytest.approx(circles.damage.sum())
    by_type = circles[circles.damage > 0].groupby("disasterGroup").damage.sum()
    assert d.groupby("disasterGroup").damage.sum().to_dict() == pytest.approx(by_type.to_dict())
    assert config.fmt_money(circles.damage.sum()) in n.label["all"]
    for g, damage in by_type.items():                                     # the written numbers are the real ones
        assert n.text[g].endswith(config.fmt_money(damage)) and D.pct(damage / by_type.sum()) in n.hover[g]
        assert config.GROUP_SHORT[g] in n.text[g] and config.GROUP_LABELS[g] in n.hover[g]


@pytest.mark.parametrize("kw", TREEMAP_CASES)
def test_treemap_areas(t, kw):
    d, _, leaf = tiles(t, **kw)
    area = leaf.groupby("disasterGroup").value.sum() / leaf.value.sum()
    share = d.groupby("disasterGroup").damage.sum() / d.damage.sum()
    assert area.min() >= D.MIN_TYPE_AREA - 1e-9
    factor = leaf.value / leaf.damage                                       # inside a type every area is in its real proportion
    assert (factor.groupby(leaf.disasterGroup).agg(lambda f: f.max() / f.min()) < 1 + 1e-9).all()
    kept = area[area > D.MIN_TYPE_AREA + 1e-9]
    assert (kept / share[kept.index]).max() == pytest.approx((kept / share[kept.index]).min())     # ... and so are the types not enlarged
    note = D.enlarged_note(d)
    for g in share.index:
        assert (f"{config.GROUP_SHORT[g]} (" in note) == (area[g] > share[g] + 1e-9 and g not in kept.index)


def test_type_areas():
    s = pd.Series({"a": 0.9, "b": 0.0605, "c": 0.0385, "d": 0.001})
    assert D.type_areas(s).to_dict() == pytest.approx({"a": 0.92 * 0.9 / 0.9605, "b": 0.92 * 0.0605 / 0.9605, "c": 0.04, "d": 0.04})
    s = pd.Series({"a": 0.959, "b": 0.0405, "c": 0.0005})                   # b falls under the floor only after c is enlarged
    assert D.type_areas(s).to_dict() == pytest.approx({"a": 0.92, "b": 0.04, "c": 0.04})
    assert D.type_areas(pd.Series({"a": 0.5, "b": 0.5})).tolist() == [0.5, 0.5] and D.type_areas(pd.Series({"a": 1.0})).tolist() == [1]


def test_treemap_order_and_small_states(t):
    d, n, leaf = tiles(t)
    top = [g for g in n.index if n.parent[g] == "all"]
    assert [config.GROUP_SHORT[g] for g in top] == sorted(config.GROUP_SHORT[g] for g in top)     # alphabetical
    for g in top:
        states = d[d.disasterGroup == g].groupby("state").damage.sum()
        small = states[states < D.SMALL_STATE * states.sum()].index
        for level, expected in ((g, states.index.difference(small)), (f"{g}/more", small)):
            shown = [i.removeprefix(f"{g}/") for i in n.index[n.parent == level] if not i.endswith("/more")]
            assert set(shown) == set(expected) and shown == sorted(shown, key=config.STATE_HE.get)
        assert f"עוד {len(small)} מדינות" in n.label[f"{g}/more"] and n.index[n.parent == g][-1] == f"{g}/more"
        assert n.text[f"{g}/more"].endswith(config.fmt_money(states[small].sum()))
    years = [i for i in n.index if n.parent[i] == "Hurricane/Tropical/LA"]
    assert years == sorted(years) and "Hurricane Katrina<br>Hurricane Rita" in leaf.hover["Hurricane/Tropical/LA/2005"]
    share = leaf.damage["Hurricane/Tropical/LA/2005"] / leaf[leaf.parent == "Hurricane/Tropical/LA"].damage.sum()
    assert f"{share:.0%} מהנזק של לואיזיאנה" in leaf.hover["Hurricane/Tropical/LA/2005"]


def test_every_state_has_a_hebrew_name(t):
    assert set(damage_by_group_state_year(t, Filters(**ALL_COVID)).state) <= set(config.STATE_HE)
    assert len(set(config.STATE_HE.values())) == len(config.STATE_HE)


def test_type_names_always_have_room(t):
    """Every combination of the type filter, at every width between the ones that type_layout checks."""
    for years in ((1999, 2023), (2017, 2017)):
        d = damage_by_group_state_year(t, Filters(years=years, include_covid=True))
        total = d.groupby("disasterGroup").damage.sum().sort_index(key=lambda g: g.map(config.GROUP_SHORT))
        for k in range(1, len(total) + 1):
            for groups in combinations(total.index, k):
                area = D.type_areas(total[list(groups)] / total[list(groups)].sum())
                ratio, one_line = D.type_layout(area)
                for width in range(713, 1034, 45):
                    for g, (w, h) in zip(area.index, D.squarify(area.tolist(), width, D.TILES_PX, ratio)):
                        need = D.ONE_LINE_PX if g in one_line else D.TWO_LINES_PX
                        assert w >= need[0] - 1 and h >= need[1] - 1, (years, groups, width)


def test_text_on():
    assert (D.text_on("#ffffff"), D.text_on("#f2a600"), D.text_on("#7b4fc9")) == (config.INK, config.INK, config.SURFACE)


@pytest.mark.parametrize("kw, charts", [
    ({}, 2),
    (ALL_COVID, 2),
    (dict(groups=("Flood",)), 2),
    (dict(years=(2024, 2026)), 2),
    (dict(years=(1960, 1980)), 0),      # before the money years
    (dict(decl_types=("FM",)), 0),      # FM has no PA money
    (dict(groups=()), 0),               # nothing selected
])
def test_render(kw, charts):
    at = AppTest.from_string(SCRIPT.format(root=str(config.ROOT), kw=kw)).run(timeout=180)
    assert not at.exception
    assert (len(at.get("plotly_chart")), len(at.info), len(at.dataframe)) == (charts, int(not charts), 0)   # no tables
    if not charts:
        return
    years = kw.get("years", config.DEFAULT_YEARS)
    notes = " ".join(c.value for c in at.caption)
    assert "קורונה" not in notes and "סקלת הגדלים" not in notes                 # removed at the user's request
    assert ("עדיין מקבלים מימון" in notes) == (years[1] >= config.FUNDING_INCOMPLETE_FROM)
    assert ("11 בספטמבר" in notes) == (years[0] <= 2001 and "groups" not in kw)
    radio = at.radio(key="damage_mode")
    assert radio.options == D.MODES and radio.value == D.MODES[0]
    radio.set_value(D.MODES[1]).run(timeout=180)
    assert not at.exception and len(at.get("plotly_chart")) == 2
