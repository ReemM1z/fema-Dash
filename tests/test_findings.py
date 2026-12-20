"""The findings are fixed Hebrew text (config.ANSWER, config.FINDINGS): recompute every number they state.

Run from the project root: python -m pytest tests/test_findings.py -q
"""
from dashboard import config as C
from dashboard import data as D
from dashboard.views.trends import yearly_declarations, yearly_money

T, F = D.load_tables(), D.Filters(real_dollars=True)   # the app's default selection


def pct(x):
    return f"{x:.0%}"


def test_answer_and_trends():
    decl = yearly_declarations(T, F).set_index("year").total
    money = yearly_money(T, F).set_index("year")
    early, late = money.loc[1999:2007], money.loc[2016:2023]
    for (y0, y1), n in {(1953, 1962): 14, (1989, 1998): 66, (1999, 2007): 124}.items():
        assert round(decl.loc[y0:y1].mean()) == n and str(n) in C.ANSWER
    assert all(115 <= decl.loc[y0:y1].mean() <= 125 for y0, y1 in [(1999, 2007), (2008, 2015), (2016, 2023)])  # "stable"
    m0, m1 = early.damage.median(), late.damage.median()
    assert f"\\${m0 / 1e9:.1f}B" in C.ANSWER and f"\\${m1 / 1e9:.1f}B" in C.ANSWER and 2.8 < m1 / m0 < 3.5
    for year in (2011, 2022):
        assert C.fmt_money(money.damage[year]) == "$8.1B" and pct(money.federalShare[year]) in C.ANSWER
    recent = money.federalShare.loc[2020:2023]
    assert f"{pct(recent.min())}–{pct(recent.max())}" in C.FINDINGS["trends"]
    assert f"לעומת {pct(early.federal.sum() / early.damage.sum())}" in C.FINDINGS["trends"]


def test_damage_types():
    g = D.damage_by_year_group(T, F)
    hurricane, total = g[g.disasterGroup == "Hurricane/Tropical"], g.damage.sum()
    by_year, peaks = g.groupby("year").damage.sum(), [2005, 2012, 2017]
    assert sorted(by_year.nlargest(3).index) == peaks
    assert f"{pct(hurricane.damage.sum() / total)} מהנזק" in C.FINDINGS["damage_types"]
    assert f"{pct(by_year[peaks].sum() / total)} " in C.FINDINGS["damage_types"]
    lowest = (hurricane.set_index("year").damage / by_year)[peaks].min()
    assert f"לפחות {pct(lowest)}" in C.FINDINGS["damage_types"]


def test_seasonality():
    damage = D.monthly_damage(T, F).set_index("month").share
    decl = D.monthly_declaration_share(T, F).pivot(index="disasterGroup", columns="month", values="share")
    text = C.FINDINGS["seasonality"]
    assert sorted(damage.nlargest(3).index) == [8, 9, 10] and text.startswith(pct(damage[[8, 9, 10]].sum()))
    assert f"בדצמבר–פברואר ({pct(decl.loc['Winter', [12, 1, 2]].sum())})" in text
    seasons = {"חורף": [12, 1, 2], "אביב": [3, 4, 5], "קיץ": [6, 7, 8], "סתיו": [9, 10, 11]}
    flood = {s: decl.loc["Flood", months].sum() for s, months in seasons.items()}
    assert max(flood, key=flood.get) == "אביב" and f"באביב ({pct(flood['אביב'])})" in text


def test_geography():
    cs, states = D.county_stats(T, F), D.state_stats(T, F).set_index("state").federal
    ratio, text = cs.ratioVsMedian.dropna(), C.FINDINGS["geography"]
    assert set(states.nlargest(3).index) == {"PR", "LA", "NY"}
    assert f"{pct(states.nlargest(3).sum() / states.sum())} מהמימון" in text
    assert f"{len(ratio):,} מחוזות" in text and f"{(ratio.abs() > .10).sum()} חורגים" in text
    assert f"({pct(cs.attrs['median'])})" in text
