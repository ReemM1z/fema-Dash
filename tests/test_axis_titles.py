"""Every axis a reader sees has a name, and the page leaves room for it below the chart.

Run from the project root: python -m pytest tests/test_axis_titles.py -q
"""
from dashboard import data as D
from dashboard.views import damage_types, geography, seasonality, trends


def titles(fig, *axes):
    return [fig.layout[a].title.text for a in axes]


def test_every_axis_is_named():
    t, f = D.load_tables(), D.Filters()
    lines = trends.timeline_figure(D.yearly_declarations(t, f), D.yearly_money(t, f), f.years)
    circles = damage_types.damage_figure(D.damage_by_year_group(t, f))
    seasons = seasonality.season_figure(D.monthly_declaration_share(t, f))
    detail = seasonality.detail_figure(D.season_declarations(t, f), "Flood")
    bars = geography.state_bars_figure(D.state_stats(t, f))
    counties = geography.county_figure(D.county_stats(t, f))
    party = geography.party_figure(D.party_money(t, f), "perYear", "x", str)
    assert all(titles(counties, "xaxis", "yaxis") + titles(party, "xaxis"))
    assert all(titles(lines, "xaxis", "xaxis2", "xaxis3", "yaxis", "yaxis2", "yaxis3"))
    assert all(titles(circles, "xaxis", "yaxis") + titles(bars, "xaxis", "yaxis") + titles(seasons, "yaxis")
               + titles(detail, "xaxis", "xaxis2", "yaxis2"))
    assert any(seasonality.X_TITLES[0] in a.text for a in seasons.layout.annotations)     # one x title for the four columns
    assert bars.layout.xaxis.visible is not False
    for fig in (trends.panel_figure(lines, (1,), 300), circles, seasons, detail, bars, counties, party):
        assert fig.layout.margin.b >= 45
