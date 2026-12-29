"""Tests for dashboard/views/seasonality.py (View 3): figure contract, T5 sentence, render() on edge filters.

Run from the project root: python -m pytest tests/test_seasonality.py -q
"""
import re

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import config
from dashboard.data import Filters, load_tables, monthly_damage, monthly_declaration_share, season_declarations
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


def test_rows_run_by_peak_season_and_other_is_last():
    assert S.by_season(config.GROUP_ORDER) == S.ROW_ORDER and S.ROW_ORDER[-1] == "Other"


def test_season_figure(t):
    ms, _ = inputs(t)
    fig = S.season_figure(ms, "Flood", "אביב")
    groups = S.by_season(set(ms.disasterGroup))
    bars, cells = fig.data[0::2], fig.data[1::2]
    assert len(bars) == len(cells) == 4 and fig.layout.barmode == "overlay"
    shares = pd.DataFrame([tr.y for tr in bars], columns=groups) / 0.7
    assert shares.sum().tolist() == pytest.approx([1] * len(groups))     # each type adds up to 100% over the seasons
    for tr, season in zip(cells, S.SEASONS):
        assert [tuple(c[:2]) for c in tr.customdata] == [(g, season) for g in groups]      # what a click reads
        assert tr.hovertemplate.endswith("<extra></extra>")
    assert [plain(x) for x in fig.layout.yaxis.ticktext] == [config.GROUP_LABELS[g] for g in groups]
    assert list(bars[0].base) == list(range(len(groups)))[::-1]          # first type on top


def test_damage_states(t):
    f = Filters(real_dollars=True)
    wide = S.damage_by_group(t, f)
    md = monthly_damage(t, f)
    assert wide.sum(axis=1).tolist() == pytest.approx(md.damage.tolist())      # the stacks add up to the month
    assert wide.columns[0] == "Hurricane/Tropical"
    states = S.damage_states(wide, S.sept11_damage(t, f))
    totals = {s: w.sum(axis=1) for s, w in states.items()}
    assert [f"{totals[s][9] / 1e9:.1f}" for s in S.STATES] == ["145.2", "135.9", "15.0", "5.7"]
    assert totals["00"].idxmax() == 12 and f"{totals['00'][12] / 1e9:.1f}" == "10.1"
    html = S.damage_html(states, md, f.years, True, True)
    assert html.count('class="bar"') == 12 and "דצמבר מוביל" in html and "**" not in html


def test_damage_bars_use_a_square_root_axis_and_labels_the_season_colours(t):
    f = Filters(real_dollars=True)
    wide = S.damage_by_group(t, f)
    html = S.damage_html(S.damage_states(wide, S.sept11_damage(t, f)), monthly_damage(t, f), f.years, True, True)
    bars = re.findall(r'class="bar" style="--s11:([\d.]+)%', html)
    months = [m for ms in S.SEASONS.values() for m in ms]
    assert len(bars) == 12 and f".dmg .bar{{width:62%;background:{S.NAVY}" in html       # every bar in one colour
    assert re.findall(r'class="months" style="color:(#\w+)"', html) == [config.SEASON_COLORS[s] for s in S.SEASONS]
    height, total = {m: float(h) for m, h in zip(months, bars)}, wide.sum(axis=1)
    assert height[9] / height[7] == pytest.approx(np.sqrt(total[9] / total[7]), rel=1e-3)
    assert S.SCALE_NOTE in html                                          # the reader is told about the scale


@pytest.mark.parametrize("top", [1.0, 3e4, 7.3e6, 2e8, 1.2e10, 1.74e11])
def test_square_root_ticks(top):
    ticks = S._sqrt_ticks(top)
    at = [S._height(v, top) for v in ticks]
    assert ticks[0] == 0 and at == sorted(at) and at[-1] <= 1 and all(b - a >= 0.13 - 1e-9 for a, b in zip(at, at[1:]))
    assert top < 10 or 3 <= len(ticks) <= 8
    assert S._height(-5, top) == 0


def test_tick_labels():
    assert [S._tick_label(v) for v in (0, 5e8, 1.5e11, 2e3)] == ["$0", "$500M", "$150B", "$2K"]


def test_conclusion_covers_every_switch_state(t):
    f = Filters(real_dollars=True)
    states = S.damage_states(S.damage_by_group(t, f), S.sept11_damage(t, f))
    totals = {s: w.sum(axis=1) for s, w in states.items()}
    said = {s: S.conclusion(totals, s, True, np.True_) for s in S.STATES}
    assert "ספטמבר נראה" in said["11"] and "**ספטמבר נשאר" in said["10"] and "**ספטמבר נשאר" in said["01"]
    assert "**דצמבר הוא החודש המסוכן בשנה** ללא אירועים חריגים" in said["00"]
    assert "חריגים" not in said["10"] + said["01"]
    assert "ההוריקנים" not in S.conclusion(totals, "00", False, True)      # nothing to remove, so not mentioned


def test_percentages_are_small_and_plain(t):
    ms, _ = inputs(t)
    for tr in S.season_figure(ms).data[0::2]:
        assert tr.textfont.size == S.PERCENT_PX and not any("<b>" in text for text in tr.text)


def test_other_is_broken_down(t):
    for f in (Filters(), Filters(years=(config.FIRST_YEAR, config.LAST_YEAR), include_covid=True)):
        d = season_declarations(t, f)
        kinds = S.breakdown(d, "Other")
        assert kinds.sum() == (d.disasterGroup == "Other").sum() and kinds.get("שונות", 0) <= 4     # nearly all are named
        by_season = sum(S.breakdown(d, "Other", s).sum() for s in S.SEASONS)
        assert by_season == kinds.sum()
    d = season_declarations(t, Filters())
    assert "רק 26 מתוך 3,032 ההכרזות" in S.other_summary(d) and "משבר מים" in S.other_summary(d)
    assert S.other_summary(d[d.disasterGroup == "Flood"]) == ""


@pytest.mark.parametrize("group", config.GROUP_ORDER)
def test_detail_figure(t, group):
    f = Filters(include_covid=True)
    d, (ms, _) = season_declarations(t, f), inputs(t, include_covid=True)
    parts, months = S.detail_figure(d, group, "קיץ").data
    assert sum(months.y) == pytest.approx(1)
    assert [o == 1 for o in months.marker.opacity] == [False] * 6 + [True] * 3 + [False] * 3
    assert sum(parts.x) <= 1 + 1e-9 and len(parts.y) <= 12


def test_click_picks_a_row_and_a_season(monkeypatch):
    def click(*cell):
        state["chart"] = {"selection": {"points": [{}, {"customdata": [*cell, "שם", "10%"]}]}}
        S._pick_from_click("chart")
        return state["season_type"], state["season_name"]
    state = {}
    monkeypatch.setattr(S.st, "session_state", state)
    assert click("Other", "קיץ") == ("Other", "קיץ")
    assert click("Other", "חורף") == ("Other", "חורף")
    assert click("Other", "חורף") == ("Other", None) and state["season_click"] == 3


def test_damage_summary():
    share = [0.02] * 12
    share[7], share[8], share[9] = 0.2, 0.47, 0.14
    md = pd.DataFrame({"month": range(1, 13), "damage": [s * 1e9 for s in share], "share": share})
    assert S.damage_summary(md, (1999, 2023)) == (
        "**\\$810M נזק מוערך** בסך הכול בשנים 1999–2023 נגרם באסונות שהתחילו בספטמבר, באוגוסט ובאוקטובר; ספטמבר לבדו: \\$470M.")
    one = md.assign(share=[0.0] * 8 + [1.0] + [0.0] * 3)
    assert S.damage_summary(one, (2005, 2005)) == f"**\\${one.damage[8] / 1e6:.0f}M נזק מוערך** בסך הכול בשנת 2005 נגרם באסונות שהתחילו בספטמבר."
    assert S.damage_summary(md, (1953, 2026)).startswith("**\\$810M נזק מוערך** בסך הכול בשנים 1999–2026 ")   # money starts 1999


@pytest.mark.parametrize("kw, charts, infos, tables", [   # tables: 2 = with money, 1 = declarations only: also the chart count
    ({}, 2, 0, 2),
    (ALL_COVID, 2, 0, 2),
    (dict(groups=("Flood",)), 2, 0, 2),
    (dict(years=(2024, 2026)), 2, 0, 2),
    (dict(years=(1960, 1980)), 2, 1, 1),      # no money: declarations only + note
    (dict(years=(1990, 1998)), 2, 1, 1),      # 1998's 3%-coverage money is not drawn
    (dict(decl_types=("FM",)), 2, 1, 1),      # FM has no PA money
    (dict(groups=()), 0, 1, 0),               # nothing to draw
])
def test_render(kw, charts, infos, tables):
    at = AppTest.from_string(SCRIPT.format(root=str(config.ROOT), kw=kw)).run(timeout=180)
    assert not at.exception
    assert (len(at.get("plotly_chart")), len(at.info), len(at.dataframe)) == (charts, infos, 0)   # no tables
    y0, y1 = kw.get("years", config.DEFAULT_YEARS)
    money = tables == 2
    if infos and charts:
        assert str(config.MONEY_FROM) in at.info[0].value if y1 < config.MONEY_FROM else "FM" in at.info[0].value
    notes = " ".join(c.value for c in at.caption)
    assert ("קורונה" in notes) == ("include_covid" in kw)
    assert ("עדיין מקבלים מימון" in notes) == (money and y1 >= config.FUNDING_INCOMPLETE_FROM)
    assert ("עמודות הנזק המוערך מתחילות" in notes) == (money and y0 < config.MONEY_FROM)
    assert ("שנה חלקית" in notes) == (y1 == config.PARTIAL_YEAR)
    assert any("נזק מוערך</strong> " in h.proto.body for h in at.get("html")) == money   # the T5 sentence under the bars
    if charts:                                                                  # winter is open by default
        only = ["Fire"] if "decl_types" in kw else ["Winter"]        # FM declarations are all fires
        assert at.session_state["season_type"] == (kw.get("groups") or only)[0]
