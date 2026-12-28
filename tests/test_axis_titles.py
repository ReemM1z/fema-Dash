"""Every axis a reader sees has a name, and the page leaves room for it below the chart.

Run from the project root: python -m pytest tests/test_axis_titles.py -q
"""
from dashboard import data as D
from dashboard.views import damage_types, geography, play_map, seasonality, trends


def titles(fig, *axes):
    return [fig.layout[a].title.text for a in axes]


def test_every_axis_is_named():
    t, f = D.load_tables(), D.Filters()
    lines = trends.timeline_figure(D.yearly_declarations(t, f), D.yearly_money(t, f), f.years)
    circles = damage_types.damage_figure(D.damage_by_year_group(t, f))
    seasons, months = seasonality.season_figure(D.monthly_declaration_share(t, f)), seasonality.damage_figure(D.monthly_damage(t, f))
    detail = seasonality.detail_figure(D.season_declarations(t, f), "Flood")
    history = play_map.history_figure(D.state_by_year(t, f), "CA")
    bars = geography.state_bars_figure(D.state_stats(t, f))
    assert all(titles(lines, "xaxis", "xaxis2", "xaxis3", "yaxis", "yaxis2", "yaxis3"))
    assert all(titles(circles, "xaxis", "yaxis") + titles(bars, "xaxis", "yaxis") + titles(seasons, "yaxis") + titles(months, "yaxis")
               + titles(detail, "xaxis", "xaxis2", "yaxis2") + titles(history, "xaxis2", "yaxis", "yaxis2"))
    for fig, text in zip((seasons, months), seasonality.X_TITLES):      # one x title for the four columns
        assert any(text in a.text for a in fig.layout.annotations)
    assert bars.layout.xaxis.visible is not False
    for fig in (trends.panel_figure(lines, (1,), 300), circles, seasons, months, detail, history, bars):
        assert fig.layout.margin.b >= 45
