"""The findings are fixed Hebrew text (config.ANSWER, config.FINDINGS): recompute every number they state.

Run from the project root: python -m pytest tests/test_findings.py -q
"""
import pandas as pd

from dashboard import config as C
from dashboard import data as D
from dashboard.views import geography, seasonality, trends
from dashboard.views.trends import yearly_declarations, yearly_money

T, F = D.load_tables(), D.Filters(real_dollars=True)   # the app's default selection


def pct(x):
    return f"{x:.0%}"


def test_answer_and_trends():
    decl = yearly_declarations(T, F).set_index("year").total
    money = yearly_money(T, F).set_index("year")
    early, late = money.loc[1999:2007], money.loc[2016:2023]
    for (y0, y1), n in {(1953, 1962): 14, (1989, 1998): 66, (1999, 2007): 124}.items():
        assert round(decl.loc[y0:y1].mean()) == n   # the rise "happened before 1999"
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
    assert f"{pct(hurricane.damage.sum() / total)} מהנזק המוערך" in C.FINDINGS["damage_types"]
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
    states = D.state_stats(T, F).set_index("state").federal
    assert set(states.nlargest(3).index) == {"PR", "LA", "NY"}
    assert f"{pct(states.nlargest(3).sum() / states.sum())} מהמימון" in C.FINDINGS["geography"]


def test_counties():
    """The county half of view 4."""
    cs, text = D.county_stats(T, F), geography.COUNTY_FINDING
    ratio = cs[cs.damage.between(3e7, 1e8)].fundingRatio.dropna()
    assert f"בין {pct(ratio.quantile(.1))} ל-{pct(ratio.quantile(.9))}" in text and len(ratio) > 300
    m = D.apply_dims(T["county_year"], F)
    for (y0, y1), label in {(1999, 2007): "1999–2007", (2017, 2023): "2017–2023"}.items():
        s = m[m.year.between(y0, y1)]
        assert f"{pct(s.federal.sum() / s.damage.sum())} באסונות של {label}" in text
    money = cs[cs.federal > 0].federal.sort_values(ascending=False)
    n_half = int((money.cumsum() < money.sum() / 2).sum()) + 1
    assert f"{n_half} מחוזות קיבלו חצי" in geography.COUNTY_MONEY
    assert f"רק {pct(money.sum() / D.state_stats(T, F).federal.sum())} מהמימון" in geography.COUNTY_MONEY


def test_party():
    """The party half of view 4: dollars per year, the storms behind them, the federal share and the count of states."""
    text, pm = geography.PARTY_FINDING, D.party_money(T, F).set_index(["stateParty", "president"])
    usd = lambda s, p: C.fmt_money(pm.perYear[s, p]).replace("$", "\\$")
    assert f"{usd('D', 'D')} בשנה תחת נשיא דמוקרטי ו-{usd('D', 'R')} תחת רפובליקני" in text
    assert f"{usd('R', 'R')} תחת נשיא רפובליקני ו-{usd('R', 'D')} תחת דמוקרטי" in text
    share = lambda s: f"{pct(pm.federalShare[s, 'D'])} מול {pct(pm.federalShare[s, 'R'])}"
    assert f"{share('D')} במדינות הדמוקרטיות" in text and f"{share('R')} ברפובליקניות" in text

    s = D.apply_dims(T["state_year"], F)
    s = s[s.year.between(*F.years)]
    s = s.assign(president=s.year.map(C.PRESIDENT_PARTY))
    for party, year, states in (("D", 2012, ["NY", "NJ"]), ("R", 2005, ["LA", "MS"])):
        own = s[s.state.isin(C.STATE_PARTY[party]) & (s.president == party)]
        part = own[(own.year == year) & own.state.isin(states)].federal.sum() / own.federal.sum()
        assert f"היא {pct(part)} מהכסף" in text, (party, part)
    g = s.groupby(["state", "president"])[["federal", "damage"]].sum()
    by_state = (g.federal / g.damage).unstack()
    own = sum(by_state.loc[c, p] > by_state.loc[c, "R" if p == "D" else "D"] for p in "DR" for c in C.STATE_PARTY[p])
    assert f"רק {own} מ-{len(C.STATE_PARTY['D']) + len(C.STATE_PARTY['R'])} המדינות" in text

    d = D.apply_dims(T["declarations"], F)
    d = d[(d.declarationType == "DR") & d.year.between(*F.years)]
    years = pd.Series(C.PRESIDENT_PARTY).loc[F.years[0]:F.years[1]].value_counts()
    rate = lambda s, p: (d.state.isin(C.STATE_PARTY[s]) & (d.year.map(C.PRESIDENT_PARTY) == p)).sum() / years[p] / len(C.STATE_PARTY[s])
    assert f"{rate('D', 'D'):.2f} הכרזות" in geography.PARTY_LIMITS and f"{rate('D', 'R'):.2f} תחת רפובליקני" in geography.PARTY_LIMITS
    assert f"({rate('R', 'D'):.2f} מול {rate('R', 'R'):.2f})" in geography.PARTY_LIMITS


def test_events():
    """config.EVENTS: FEMA's titles name the event, and the listed states hold the stated share of that year's damage."""
    f = D.Filters(years=(1999, 2026), include_covid=True)
    decl, money = D.apply_dims(T["declarations"], f), D.apply_dims(T["state_year"], f)
    for (year, group), e in C.EVENTS.items():
        titles = " ".join(decl[(decl.year == year) & (decl.disasterGroup == group)].declarationTitle)
        assert all(word in titles for word in e.titles), (year, group)
        if e.states:
            by_state = money[(money.year == year) & (money.disasterGroup == group)].groupby("state").damage.sum()
            assert pct(by_state[list(e.states)].sum() / by_state.sum()) == e.share, (year, group)
            assert set(by_state.nlargest(len(e.states)).index) == set(e.states), (year, group)


def test_key_years():
    """The cards on the trends page."""
    decl, money = yearly_declarations(T, F).set_index("year"), yearly_money(T, F).set_index("year")
    assert round(decl.total.loc[1999:2023].mean()) == trends.AVERAGE_DECL
    for year, (_, numbers, _) in trends.KEY_YEARS.items():
        assert numbers.startswith(f"{decl.total[year]} הכרזות") and f"\\{C.fmt_money(money.damage[year])} " in numbers
    assert decl.total.loc[1999:2023].idxmax() == 2011 and decl.FM[2011] == 114 and "114 מהן" in trends.KEY_YEARS[2011][2]
    d = D.apply_dims(T["declarations"], F)
    assert d[(d.year == 2005) & d.declarationTitle.str.contains("KATRINA EVACUATION")].shape[0] == 41
    islands = d[(d.year == 2017) & d.state.isin(["PR", "VI"])]
    assert len(islands) == 8 and set(islands.declarationTitle) == {"HURRICANE MARIA", "HURRICANE IRMA"}
    s = D.apply_dims(T["state_year"], F)
    s = s[s.year == 2017]
    assert pct(s[s.state.isin(["PR", "VI"]) & (s.disasterGroup == "Hurricane/Tropical")].damage.sum() / s.damage.sum()) == "89%"
    for year in (2005, 2012):
        assert C.EVENTS[year, "Hurricane/Tropical"].share in trends.KEY_YEARS[year][2]


def test_september_note():
    m = D.apply_dims(T["pa_year_month"], F)
    m = m[m.year.between(*F.years)]
    by = lambda month, col: (lambda d: d.groupby(col).damage.sum() / d.damage.sum())(m[m.month == month])
    text = seasonality.EXPLAIN_DAMAGE
    sep = m[m.month == 9]
    for amount in (sep.damage.sum(), sep[sep.disasterGroup == "Hurricane/Tropical"].damage.sum(), sep[sep.year == 2017].damage.sum()):
        assert C.fmt_money(amount).replace("$", "\\$") in text
    assert by(9, "year").idxmax() == 2017 and "2017" in text
    assert by(8, "year").idxmax() == 2005 and by(10, "year").idxmax() == 2012
    share, _ = seasonality.season_share(D.monthly_declaration_share(T, F))
    for group, season in (("Winter", "חורף"), ("Flood", "אביב"), ("Fire", "קיץ")):
        assert pct(share.loc[group, season]) in seasonality.EXPLAIN_TYPES
