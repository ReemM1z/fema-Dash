"""Tests for dashboard/data.py: output contract, conservation against notes/data_profile.md, filter logic.

Run from the project root: python -m pytest tests/test_data.py -q
"""
import importlib.util
import re

import pytest

from dashboard import config, data as D
from dashboard.data import Filters

ALL_YEARS = (config.FIRST_YEAR, config.LAST_YEAR)
ALL = Filters(years=ALL_YEARS, include_covid=True)
ORLEANS = "22071"
PROFILE = (config.ROOT / "notes" / "data_profile.md").read_text(encoding="utf-8")
COLUMNS = {
    "yearly_declarations": ["year", "DR", "EM", "FM", "total"],
    "yearly_money": ["year", "damage", "federal", "federalShare", "incomplete", "partial"],
    "damage_by_year_group": ["year", "disasterGroup", "damage", "federal"],
    "monthly_declaration_share": ["disasterGroup", "month", "nDeclarations", "share"],
    "monthly_damage": ["month", "damage", "share"],
    "county_stats": ["fips", "state", "countyName", "damage", "federal", "nDeclarations", "fundingRatio",
                     "ratioVsMedian", "topDisasterTitle", "topDisasterYear", "topDisasterGroup"],
    "state_stats": ["state", "damage", "federal", "damage_county", "damage_statewide", "damage_no_county",
                    "statewideShare"],
}
TOP_COLUMNS = ["disasterNumber", "declarationTitle", "year", "disasterGroup", "declarationType",
               "damage", "federal", "federalShare"]


def profile(pattern):
    """A number from the auto-generated data profile (thousands commas dropped)."""
    return float(re.search(pattern, PROFILE).group(1).replace(",", ""))


@pytest.fixture(scope="module")
def t():
    return D.load_tables()


def test_constants_match_prepare_data():
    spec = importlib.util.spec_from_file_location("prepare_data", config.ROOT / "src" / "prepare_data.py")
    prep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prep)
    for name in ["MONEY_FROM", "FUNDING_INCOMPLETE_FROM", "PARTIAL_YEAR", "MIN_DAMAGE_FOR_RATIO", "RATIO_RANGE"]:
        assert getattr(config, name) == getattr(prep, name), name
    assert sorted(config.GROUP_ORDER) == sorted(set(prep.GROUP_OF.values()))


def test_load_tables_types(t):
    assert {"declarations", "pa_year_month", "county_year", "state_year", "county_disaster", "county_lookup"} <= set(t)
    flags = {"isCovid", "hasPA", "paProgramDeclared", "partialYear", "fundingIncomplete", "moneyReliable"}
    for name, df in t.items():
        for col in flags & set(df.columns):
            assert df[col].dtype == bool, (name, col)
        if "fips" in df:
            assert df.fips.str.fullmatch(r"\d{5}").all(), name


@pytest.mark.parametrize("f", [Filters(), ALL, Filters(groups=()), Filters(years=(1953, 1960)),
                               Filters(decl_types=("FM",))])
def test_output_contract(t, f):
    for name, cols in COLUMNS.items():
        assert list(getattr(D, name)(t, f).columns) == cols, name
    assert list(D.county_top_disasters(t, f, ORLEANS).columns) == TOP_COLUMNS
    assert set(D.kpis(t, f)) == {"n_declarations", "damage", "federal", "federal_share", "includes_incomplete_years"}
    assert len(D.yearly_declarations(t, f)) == config.LAST_YEAR - config.FIRST_YEAR + 1
    assert len(D.monthly_damage(t, f)) == 12


def test_full_range_matches_profile(t):
    k = D.kpis(t, ALL)
    assert k["damage"] == pytest.approx(profile(r"projectAmount \$([\d.]+)B") * 1e9, abs=0.1e9)
    assert k["federal"] == pytest.approx(profile(r"federalShareObligated \$([\d.]+)B") * 1e9, abs=0.1e9)
    assert k["n_declarations"] == profile(r"([\d,]+) unique declarations")
    cs = D.county_stats(t, ALL)
    assert cs.attrs["median"] == pytest.approx(profile(r"Median county funding ratio: ([\d.]+)"), abs=0.002)
    assert cs.fundingRatio.notna().sum() == profile(r"with a valid funding ratio .*?: ([\d,]+)")
    assert cs.damage.sum() == pytest.approx(t["county_long"].damage.sum())
    assert D.state_stats(t, ALL).damage.sum() == pytest.approx(k["damage"])
    assert D.monthly_damage(t, ALL).damage.sum() == pytest.approx(k["damage"])


def test_excluding_covid_removes_exactly_covid_money(t):
    on, off = D.kpis(t, ALL), D.kpis(t, Filters(years=ALL_YEARS))
    covid = t["pa_year_month"].query("isCovid")
    assert on["damage"] - off["damage"] == pytest.approx(covid.damage.sum())
    assert on["federal"] - off["federal"] == pytest.approx(covid.federal.sum())
    assert on["damage"] - off["damage"] == pytest.approx(profile(r"COVID-19 damage: \$([\d.]+)B") * 1e9, abs=0.1e9)
    assert on["n_declarations"] - off["n_declarations"] == profile(r"COVID-19 \((\d+) declarations\)")
    states_off = D.state_stats(t, Filters(years=ALL_YEARS)).damage.sum()
    assert D.state_stats(t, ALL).damage.sum() - states_off == pytest.approx(covid.damage.sum())


def test_group_subsets_never_increase_totals(t):
    full = D.kpis(t, ALL)
    parts = [D.kpis(t, Filters(years=ALL_YEARS, include_covid=True, groups=(g,))) for g in config.GROUP_ORDER]
    for key in ["damage", "federal", "n_declarations"]:
        assert all(p[key] <= full[key] for p in parts), key
        assert sum(p[key] for p in parts) == pytest.approx(full[key]), key
    sub, base = Filters(groups=("Hurricane/Tropical", "Flood")), Filters()
    assert D.county_stats(t, sub).damage.sum() <= D.county_stats(t, base).damage.sum()
    assert D.state_stats(t, sub).federal.sum() <= D.state_stats(t, base).federal.sum()
    assert (D.yearly_declarations(t, sub).total <= D.yearly_declarations(t, base).total).all()


def test_year_filter_limits_years(t):
    f = Filters(years=(2005, 2010))
    assert D.damage_by_year_group(t, f).year.unique().tolist() == list(range(2005, 2011))
    assert D.damage_by_year_group(t, Filters(years=(1953, 1998))).empty      # money years start at MONEY_FROM
    assert D.yearly_money(t, f).year.tolist() == list(range(config.MONEY_FROM, config.LAST_YEAR + 1))  # overview
    top = D.county_top_disasters(t, f, ORLEANS)
    assert len(top) == 3 and top.year.between(2005, 2010).all()
    assert D.county_stats(t, f).topDisasterYear.dropna().between(2005, 2010).all()
    money = t["pa_yearly"].query("2005 <= year <= 2010 and not isCovid")
    assert D.kpis(t, f)["damage"] == pytest.approx(money.damage.sum())


def test_stack_totals_match_money_line(t):
    stack = D.damage_by_year_group(t, Filters()).groupby("year").damage.sum()
    line = D.yearly_money(t, Filters()).set_index("year").damage
    assert stack.tolist() == pytest.approx(line.loc[stack.index].tolist())


def test_monthly_shares(t):
    md = D.monthly_damage(t, Filters())
    assert md.month.tolist() == list(range(1, 13)) and md.share.sum() == pytest.approx(1)
    ms = D.monthly_declaration_share(t, Filters())
    assert ms.groupby("disasterGroup").size().eq(12).all()
    assert ms.groupby("disasterGroup").share.sum().tolist() == pytest.approx([1] * ms.disasterGroup.nunique())
    sept = D.monthly_damage(t, Filters(years=ALL_YEARS)).set_index("month").share[9]
    assert sept == pytest.approx(profile(r"\| 9 \| ([\d.]+)% \|") / 100, abs=0.005)


def test_county_stats_rules(t):
    cs = D.county_stats(t, Filters())
    r = cs.dropna(subset=["fundingRatio"])
    assert r.fundingRatio.between(*config.RATIO_RANGE).all() and (r.damage >= config.MIN_DAMAGE_FOR_RATIO).all()
    assert cs.ratioVsMedian.median() == pytest.approx(0)
    assert cs.fips.is_unique and cs.countyName.notna().all()
    orleans = cs.set_index("fips").loc[ORLEANS]
    assert "KATRINA" in orleans.topDisasterTitle and orleans.topDisasterYear == 2005


def test_county_options(t):
    opts = D.county_options(t)
    assert opts.fips.is_unique and opts.label.is_unique and opts.label.notna().all()
    labels = dict(zip(opts.fips, opts.label))
    assert labels[ORLEANS] == "Orleans, LA"
    assert labels["51760"] == "Richmond city, VA" and labels["51159"] == "Richmond, VA"


def test_geojson_covers_county_damage(t):
    gj = D.load_counties_geojson()
    ids = {ft["id"] for ft in gj["features"]}
    cs = D.county_stats(t, ALL)
    assert not any(i.startswith("72") for i in ids)             # Puerto Rico is outside the projection
    cs = cs[cs.state != "PR"]
    assert cs.loc[cs.fips.isin(ids), "damage"].sum() / cs.damage.sum() >= 0.999
    ft = gj["features"][0]
    x, y = ft["geometry"]["coordinates"][0][0]
    assert ft["properties"] == {} and (round(x, 3), round(y, 3)) == (x, y)


def test_real_dollars(t):
    """CPI factors: 1 in the base year, > 1 before it; money scales per year, ratios within a year do not."""
    fac = D.cpi_factors()
    assert fac[config.CPI_BASE_YEAR] == pytest.approx(1) and fac[1999] > 1.8 and fac.notna().all()
    nom, real = D.yearly_money(t, Filters()), D.yearly_money(t, Filters(real_dollars=True))
    y = real.year.isin(range(1999, 2024))
    assert (real.damage[y] / nom.damage[y]).tolist() == pytest.approx(fac[real.year[y]].tolist())
    assert real.federalShare[y].tolist() == pytest.approx(nom.federalShare[y].tolist())
    assert D.kpis(t, Filters(real_dollars=True))["damage"] > D.kpis(t, Filters())["damage"]
    assert D.yearly_declarations(t, Filters(real_dollars=True)).equals(D.yearly_declarations(t, Filters()))
