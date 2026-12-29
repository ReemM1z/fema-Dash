"""Data layer of the dashboard: cached loaders, the global Filters and pure-pandas aggregations.

Tables come from src/prepare_data.py (data/processed/*.csv). Money is in USD: damage = sum of
projectAmount (estimated rebuild cost), federal = sum of federalShareObligated. Every aggregation
applies the sidebar dims (apply_dims) and, unless its docstring says otherwise, the selected years.
With Filters.real_dollars, apply_dims also converts money to CPI_BASE_YEAR dollars by declaration year
(CPI-U annual averages, data/processed/cpi_annual.csv). Ratios (federal share, funding ratio) are unchanged
within a year, since both sides are scaled by the same factor.
"""
import json
import string
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd
import streamlit as st

from dashboard.config import (CPI_BASE_YEAR, DATA_DIR, DECL_TYPES, DEFAULT_YEARS, FIRST_YEAR, FUNDING_INCOMPLETE_FROM,
                              GEOJSON_PATH, GROUP_ORDER, LAST_YEAR, MIN_DAMAGE_FOR_RATIO, MONEY_FROM,
                              PARTIAL_YEAR, PRESIDENT_PARTY, RATIO_RANGE, STATE_PARTY)

GEO_LEVELS = ["county", "statewide", "no_county"]


@dataclass(frozen=True)
class Filters:
    years: tuple = DEFAULT_YEARS
    include_covid: bool = False
    decl_types: tuple = tuple(DECL_TYPES)
    groups: tuple = tuple(GROUP_ORDER)
    real_dollars: bool = False   # the app turns this on by default; the dataclass default keeps raw sums


@st.cache_resource(show_spinner=False)
def load_tables():
    """Every CSV in data/processed, keyed by file stem. True/False columns load as bool. Loaded once per process
    and shared (cache_resource: no copy per rerun), so nothing may modify these frames in place."""
    return {p.stem: pd.read_csv(p, dtype={"fips": str, "stateFips": str}) for p in sorted(DATA_DIR.glob("*.csv"))}


def _albers_usa(lon, lat, state):
    """d3's "albers usa" (equal area; Alaska at 0.35 scale and Hawaii moved under the Southwest), returned as
    made-up lon/lat around (0, 0): a Mercator tile map draws them back as the Albers picture."""
    (p0, p1), rotate, center, scale, shift = {
        "02": ((55, 65), 154, (-2, 58.5), 0.35, (-0.307, -0.201)),
        "15": ((8, 18), 157, (-3, 19.9), 1, (-0.205, -0.212)),
    }.get(state, ((29.5, 45.5), 96, (-0.6, 38.7), 1, (0, 0)))
    s0 = np.sin(np.radians(p0))
    n = (s0 + np.sin(np.radians(p1))) / 2
    c = 1 + s0 * (2 * n - s0)

    def conic(lam, phi):
        r = np.sqrt(c - 2 * n * np.sin(np.radians(phi))) / n
        return r * np.sin(n * np.radians(lam)), -r * np.cos(n * np.radians(lam))

    x, y = conic((lon + rotate + 180) % 360 - 180, lat)      # the Aleutians cross the date line
    x0, y0 = conic(*center)
    x, y = (x - x0) * scale + shift[0], (y - y0) * scale + shift[1]
    return 60 * x, np.degrees(np.arctan(np.sinh(np.radians(60 * y))))


@st.cache_resource(show_spinner=False)
def load_counties_geojson():
    """County polygons keyed by 5-digit FIPS in "id", projected by _albers_usa and rounded (~100 m); properties
    dropped. Puerto Rico is outside the projection, so it is left out."""
    def project(c, state):
        if not isinstance(c[0][0], (int, float)):
            return [project(x, state) for x in c]
        return np.column_stack(_albers_usa(*np.array(c, dtype=float).T, state)).round(3).tolist()
    gj = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "id": ft["id"], "properties": {},
         "geometry": {"type": ft["geometry"]["type"],
                      "coordinates": project(ft["geometry"]["coordinates"], ft["id"][:2])}}
        for ft in gj["features"] if ft["id"][:2] != "72"]}


def county_rings(feature):
    """Every ring (list of [lon, lat]) of a county polygon."""
    g = feature["geometry"]
    return [r for p in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]) for r in p]


def state_borders(geojson):
    """(lon, lat) of the lines between states, None between segments: county edges shared by two states."""
    edges = [(ft["id"][:2], [(frozenset((tuple(a), tuple(b))), a, b) for a, b in zip(r, r[1:])])
             for ft in geojson["features"] for r in county_rings(ft)]
    owners = {}
    for state, ring in edges:
        for key, _, _ in ring:
            owners.setdefault(key, set()).add(state)
    line = []
    for state, ring in edges:
        for key, a, b in ring:
            if len(owners[key]) > 1 and state == min(owners[key]):       # draw each shared edge once
                line += [b] if line and line[-1] == a else [[None, None], a, b]
    return [p[0] for p in line], [p[1] for p in line]


@lru_cache(maxsize=1)
def cpi_factors():
    """year -> CPI[CPI_BASE_YEAR] / CPI[year] for every year FIRST_YEAR..LAST_YEAR. Years before the CPI table
    (no PA money there) take its first factor."""
    cpi = pd.read_csv(DATA_DIR / "cpi_annual.csv").set_index("year").cpi
    factor = cpi.loc[CPI_BASE_YEAR] / cpi
    return factor.reindex(range(FIRST_YEAR, LAST_YEAR + 1)).bfill().ffill()


# Aggregations are cached per Filters (+ fips). Their first argument is named _t so Streamlit does not hash the
# tables: the app always passes the one load_tables() result. st.cache_data hands back a copy, so callers may
# modify what they get. Outside a Streamlit run (tests) the cache lives in memory and behaves the same.
cached = st.cache_data(show_spinner=False, max_entries=64)


def apply_dims(df, f):
    """Keep the selected declaration types and disaster groups; drop COVID unless included. With
    f.real_dollars, damage and federal become CPI_BASE_YEAR dollars (by the row's year)."""
    keep = df.declarationType.isin(f.decl_types) & df.disasterGroup.isin(f.groups)
    if not f.include_covid:
        keep &= ~df.isCovid
    out = df[keep]
    money = [c for c in ("damage", "federal") if c in out.columns]
    if f.real_dollars and money and "year" in out.columns:
        factor = out.year.map(cpi_factors()).to_numpy()
        out = out.assign(**{c: out[c].to_numpy() * factor for c in money})
    return out


def _in_years(df, f, first=FIRST_YEAR):
    return df[df.year.between(max(f.years[0], first), f.years[1])]


def _present_groups(df):
    return [g for g in GROUP_ORDER if g in set(df.disasterGroup)]


def _funding_ratio(damage, federal):
    ratio = federal / damage.where(damage > 0)
    return ratio.where((damage >= MIN_DAMAGE_FOR_RATIO) & ratio.between(*RATIO_RANGE))


@cached
def yearly_declarations(_t, f):
    """Declarations per year by type, every year FIRST_YEAR..LAST_YEAR. Overview: ignores f.years."""
    idx = pd.MultiIndex.from_product([range(FIRST_YEAR, LAST_YEAR + 1), DECL_TYPES],
                                     names=["year", "declarationType"])
    out = (apply_dims(_t["decl_yearly"], f).groupby(["year", "declarationType"]).nDeclarations.sum()
           .reindex(idx, fill_value=0).unstack()[DECL_TYPES])
    out["total"] = out.sum(axis=1)
    return out.rename_axis(columns=None).reset_index()


@cached
def yearly_money(_t, f):
    """Damage, federal and federal share per year, MONEY_FROM..LAST_YEAR. Overview: ignores f.years."""
    years = pd.RangeIndex(MONEY_FROM, LAST_YEAR + 1, name="year")
    out = apply_dims(_t["pa_yearly"], f).groupby("year")[["damage", "federal"]].sum().reindex(years, fill_value=0.0)
    out["federalShare"] = out.federal / out.damage.where(out.damage > 0)
    out["incomplete"] = out.index >= FUNDING_INCOMPLETE_FROM
    out["partial"] = out.index == PARTIAL_YEAR
    return out.reset_index()


@cached
def yearly_leaders(_t, f):
    """Per selected money year with damage: the disaster group and the declaration type with the most damage, each with its
    share of the year. Columns: group, groupShare, declType, declShare."""
    d = _in_years(apply_dims(_t["pa_yearly"], f), f, MONEY_FROM)
    total = d.groupby("year").damage.sum()
    total = total[total > 0]
    out = pd.DataFrame(index=total.index)
    for column, name in (("disasterGroup", "group"), ("declarationType", "decl")):
        wide = d.groupby(["year", column]).damage.sum().unstack().loc[total.index]
        out[name if name == "group" else "declType"] = wide.idxmax(axis=1)
        out[f"{name}Share"] = wide.max(axis=1) / total
    return out


@cached
def damage_by_year_group(_t, f):
    """Long year x disasterGroup money for the selected years from MONEY_FROM on; every year x every
    group present (in GROUP_ORDER), zeros filled."""
    d = _in_years(apply_dims(_t["pa_yearly"], f), f, MONEY_FROM)
    idx = pd.MultiIndex.from_product([range(max(f.years[0], MONEY_FROM), f.years[1] + 1), _present_groups(d)],
                                     names=["year", "disasterGroup"])
    return d.groupby(["year", "disasterGroup"])[["damage", "federal"]].sum().reindex(idx, fill_value=0.0).reset_index()


@cached
def damage_by_group_state_year(_t, f):
    """Damage (Statewide money included) per disaster group, state and year of the selected years from MONEY_FROM on, with
    names = the titles of the declarations behind it, oldest first ("Hurricane Katrina"). Adds up to damage_by_year_group."""
    keys = ["disasterGroup", "state", "year"]
    d = _in_years(apply_dims(_t["state_year"], f), f, MONEY_FROM).groupby(keys, as_index=False).damage.sum()
    names = _in_years(apply_dims(_t["declarations"], f), f, MONEY_FROM)
    names = names[names.hasPA].sort_values("incidentBeginDate").groupby(keys).declarationTitle.agg(
        lambda s: [string.capwords(title) for title in s.unique()]).rename("names")
    return d.join(names, on=keys)


@cached
def big_damage(_t, f):
    """The damage of Fire 2001 (the September 11 attacks) in the filter's dollars, whatever else the filter hides: view 2
    explains the circles from this size up."""
    d = apply_dims(_t["pa_yearly"], Filters(real_dollars=f.real_dollars))
    return float(d[(d.year == 2001) & (d.disasterGroup == "Fire")].damage.sum())


@cached
def season_declarations(_t, f):
    """One row per declaration in the filter: year, month of the incident's start, state, disasterGroup and FEMA's title."""
    d = _in_years(apply_dims(_t["declarations"], f), f)
    return d[["year", "month", "state", "disasterGroup", "declarationTitle"]].reset_index(drop=True)


@cached
def monthly_declaration_share(_t, f):
    """Per group, the share of its declarations whose incident began in each month (sums to 1 per group)."""
    d = _in_years(apply_dims(_t["declarations"], f), f)
    idx = pd.MultiIndex.from_product([_present_groups(d), range(1, 13)], names=["disasterGroup", "month"])
    out = d.groupby(["disasterGroup", "month"]).size().reindex(idx, fill_value=0).rename("nDeclarations").reset_index()
    out["share"] = out.nDeclarations / out.groupby("disasterGroup").nDeclarations.transform("sum")
    return out


@cached
def monthly_damage(_t, f):
    """Damage by incident-begin month (12 rows); share = month / total of the selection (0 if empty)."""
    d = _in_years(apply_dims(_t["pa_year_month"], f), f)
    out = d.groupby("month").damage.sum().reindex(range(1, 13), fill_value=0.0).rename_axis("month").reset_index()
    total = out.damage.sum()
    out["share"] = out.damage / total if total else 0.0
    return out


def _county_names(t):
    """county_lookup with display names: FIPS when unnamed, " city" on independent cities that share a
    county's name in the same state (Baltimore, St. Louis, Richmond VA...)."""
    lk = t["county_lookup"]
    city = (lk.duplicated(["state", "countyName"], keep=False) & lk.countyName.notna()
            & (lk.fips.str[2:] >= "500"))
    return lk.assign(countyName=lk.countyName.where(~city, lk.countyName + " city").fillna(lk.fips))


@cached
def county_stats(_t, f):
    """One row per county with declarations or county-level money in the filter.
    attrs["median"] = median fundingRatio of these counties; ratioVsMedian = fundingRatio - median."""
    out = _in_years(apply_dims(_t["county_year"], f), f).groupby("fips")[["damage", "federal", "nDeclarations"]].sum()
    out["fundingRatio"] = _funding_ratio(out.damage, out.federal)
    median = out.fundingRatio.median()
    out["ratioVsMedian"] = out.fundingRatio - median
    cd = _in_years(apply_dims(_t["county_disaster"], f), f)
    top = (cd.loc[cd.groupby("fips").damage.idxmax()].set_index("fips")[["declarationTitle", "year", "disasterGroup"]]
           .set_axis(["topDisasterTitle", "topDisasterYear", "topDisasterGroup"], axis=1))
    out = _county_names(_t).join(out, on="fips", how="inner").join(top, on="fips").reset_index(drop=True)
    out.attrs["median"] = median
    return out


@cached
def state_stats(_t, f):
    """Per state, all PA money including Statewide and no-county projects; sorted by federal, descending."""
    s = _in_years(apply_dims(_t["state_year"], f), f)
    levels = (s.groupby(["state", "geoLevel"]).damage.sum().unstack(fill_value=0.0)
              .reindex(columns=GEO_LEVELS, fill_value=0.0).add_prefix("damage_"))
    out = s.groupby("state")[["damage", "federal"]].sum().join(levels)
    out["statewideShare"] = out.damage_statewide / out.damage.where(out.damage > 0)
    return out.reset_index().sort_values("federal", ascending=False, ignore_index=True)


@cached
def party_money(_t, f):
    """Federal money by the state's party (rows of STATE_PARTY) and the president's party, Statewide money included and
    territories left out: nYears = selected money years with such a president, perYear = federal / nYears, and
    federalShare = federal / damage. A president's party with no selected year has no rows."""
    years = pd.Series(PRESIDENT_PARTY).loc[max(f.years[0], MONEY_FROM):f.years[1]].value_counts()
    s = _in_years(apply_dims(_t["state_year"], f), f, MONEY_FROM)
    s = s.assign(stateParty=s.state.map({c: p for p, codes in STATE_PARTY.items() for c in codes}),
                 president=s.year.map(PRESIDENT_PARTY))
    idx = pd.MultiIndex.from_product([STATE_PARTY, [p for p in ("D", "R") if p in years.index]],
                                     names=["stateParty", "president"])
    out = s.groupby(["stateParty", "president"])[["damage", "federal"]].sum().reindex(idx, fill_value=0.0).reset_index()
    out["nYears"] = out.president.map(years)
    out["perYear"] = out.federal / out.nYears
    out["federalShare"] = out.federal / out.damage.where(out.damage > 0)
    return out


@cached
def county_top_disasters(_t, f, fips, n=3):
    """The n declarations with the largest damage in one county within the filter."""
    d = _in_years(apply_dims(_t["county_disaster"], f), f)
    out = d[d.fips == fips].nlargest(n, "damage")
    out = out.assign(federalShare=out.federal / out.damage.where(out.damage > 0))
    return out[["disasterNumber", "declarationTitle", "year", "disasterGroup", "declarationType",
                "damage", "federal", "federalShare"]].reset_index(drop=True)


@cached
def county_options(_t):
    """Search list for the county box: fips + "County Name, ST", sorted by label (case-insensitive)."""
    lk = _county_names(_t)
    return (lk.assign(label=lk.countyName + ", " + lk.state)[["fips", "label"]]
            .sort_values("label", key=lambda s: s.str.lower(), ignore_index=True))


@cached
def kpis(_t, f):
    """Headline numbers for the selected years and dims (unique declarations; money incl. all geo levels)."""
    n = _in_years(apply_dims(_t["declarations"], f), f).disasterNumber.nunique()
    m = _in_years(apply_dims(_t["pa_year_month"], f), f)
    damage, federal = float(m.damage.sum()), float(m.federal.sum())
    return dict(n_declarations=int(n), damage=damage, federal=federal,
                federal_share=federal / damage if damage > 0 else float("nan"),
                includes_incomplete_years=f.years[1] >= FUNDING_INCOMPLETE_FROM)
