"""
prepare_data.py - Part 2: cleaning, joining and aggregating the two FEMA tables.

Inputs (project root, raw OpenFEMA downloads):
    table_2.csv  Disaster Declarations Summaries v2   (row = declaration x designated area)
    table_1.csv  Public Assistance Funded Projects v2 (row = one funded PA project)

Outputs:
    data/processed/*.csv  - declaration-level base table + summary tables for the dashboard
    notes/data_profile.md - cardinalities, ranges, sanity checks and key facts for the report

Run (from the project root):
    python src/prepare_data.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DECL = ROOT / "table_2.csv"
RAW_PA = ROOT / "table_1.csv"
OUT = ROOT / "data" / "processed"
PROFILE_MD = ROOT / "notes" / "data_profile.md"

# Only the columns the visualization actually uses (report section 2c).
DECL_COLS = ["disasterNumber", "state", "declarationType", "declarationDate", "incidentType",
             "declarationTitle", "incidentBeginDate", "paProgramDeclared", "fipsStateCode",
             "fipsCountyCode", "placeCode", "designatedArea"]
PA_COLS = ["gmProjectId", "disasterNumber", "county", "countyCode", "stateAbbreviation",
           "stateNumberCode", "projectAmount", "federalShareObligated"]

# 27 FEMA incident types -> 8 disaster groups (keeps colour/legend count <= 8).
GROUP_OF = {
    "Hurricane": "Hurricane/Tropical", "Typhoon": "Hurricane/Tropical",
    "Tropical Storm": "Hurricane/Tropical", "Tropical Depression": "Hurricane/Tropical",
    "Severe Storm": "Severe Storm", "Tornado": "Severe Storm",
    "Straight-Line Winds": "Severe Storm", "Coastal Storm": "Severe Storm",
    "Flood": "Flood", "Dam/Levee Break": "Flood",
    "Snowstorm": "Winter", "Severe Ice Storm": "Winter", "Winter Storm": "Winter", "Freezing": "Winter",
    "Fire": "Fire",
    "Earthquake": "Geologic", "Volcanic Eruption": "Geologic", "Tsunami": "Geologic",
    "Mud/Landslide": "Geologic",
    "Biological": "Biological",
    "Drought": "Other", "Fishing Losses": "Other", "Chemical": "Other", "Toxic Substances": "Other",
    "Human Cause": "Other", "Terrorist": "Other", "Other": "Other",
}
GROUP_HE = {
    "Hurricane/Tropical": "הוריקן וסערה טרופית", "Severe Storm": "סערה קשה וטורנדו",
    "Flood": "שיטפון", "Winter": "סופת חורף, שלג וקרח", "Fire": "שריפה",
    "Geologic": "גיאולוגי (רעידת אדמה, הר געש, מפולת)", "Biological": "ביולוגי (קורונה)",
    "Other": "אחר (בצורת, כימי, טרור...)",
}

MONEY_FROM = 1999                     # PA table covers 1 of 55 DR declarations of 1998
MIN_DAMAGE_FOR_RATIO = 1_000_000      # below $1M a county's ratio is too noisy
RATIO_RANGE = (0.25, 1.0)             # outside this range -> damage estimate is unreliable
PARTIAL_YEAR = 2026                   # data snapshot ends Oct-Nov 2026
FUNDING_INCOMPLETE_FROM = 2024        # recent disasters are still receiving obligations
FILTER_DIMS = ["declarationType", "disasterGroup", "isCovid"]  # dashboard filters

facts = {}       # key numbers for the report, written to notes/data_profile.md
checks = []      # (name, passed, detail)


def check(name, passed, detail=""):
    checks.append((name, bool(passed), detail))
    print(f"[{'OK ' if passed else 'FAIL'}] {name} {detail}")


def md_table(df, floatfmt="{:,.2f}"):
    """Minimal DataFrame -> Markdown table (no tabulate dependency)."""
    cols = list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for row in df.itertuples(index=False):        # itertuples keeps each column's dtype
        cells = []
        for v in row:
            if isinstance(v, (float, np.floating)):
                cells.append("" if pd.isna(v) else floatfmt.format(v))
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


# --------------------------------------------------------------------------- declarations
def load_declarations():
    rows = pd.read_csv(RAW_DECL, dtype=str, usecols=DECL_COLS)
    facts["decl_rows"] = len(rows)
    facts["decl_raw_cols"] = len(pd.read_csv(RAW_DECL, nrows=0).columns)

    # attributes that must be constant within one declaration
    per_decl = ["state", "declarationType", "declarationDate", "incidentType",
                "declarationTitle", "incidentBeginDate"]
    const = rows.groupby("disasterNumber")[per_decl].nunique().max().max() == 1
    check("declaration attributes constant per disasterNumber", const)
    check("(disasterNumber, placeCode) is a unique key of table_2",
          not rows.duplicated(["disasterNumber", "placeCode"]).any())

    unmapped = set(rows.incidentType) - set(GROUP_OF)
    check("every incidentType mapped to a group", not unmapped, str(unmapped or ""))

    decl = rows.drop_duplicates("disasterNumber")[["disasterNumber"] + per_decl].copy()
    decl["declarationDate"] = pd.to_datetime(decl.declarationDate, format="ISO8601")
    decl["incidentBeginDate"] = pd.to_datetime(decl.incidentBeginDate, format="ISO8601")
    decl["year"] = decl.declarationDate.dt.year
    decl["month"] = decl.incidentBeginDate.dt.month
    decl["disasterGroup"] = decl.incidentType.map(GROUP_OF)
    decl["isCovid"] = decl.declarationTitle.str.contains("COVID", case=False)
    # PA is designated per area, so a declaration offers PA if any of its areas got it
    pa_any = rows.paProgramDeclared.eq("1").groupby(rows.disasterNumber).any()
    decl["paProgramDeclared"] = decl.disasterNumber.map(pa_any)
    bio = decl.incidentType.eq("Biological")
    check("all Biological declarations are COVID-19", (decl.isCovid == bio).all(),
          f"({bio.sum()} declarations)")

    n_areas = rows.groupby("disasterNumber").size().rename("nDesignatedAreas")
    decl = decl.join(n_areas, on="disasterNumber")

    # declaration x county (FIPS) - 000 = statewide or tribal area, not a county
    cty = rows[rows.fipsCountyCode != "000"].copy()
    cty["fips"] = cty.fipsStateCode + cty.fipsCountyCode
    decl_county = cty.drop_duplicates(["disasterNumber", "fips"])[["disasterNumber", "fips"]]
    facts["decl_rows_dup_fips"] = int(cty.duplicated(["disasterNumber", "fips"]).sum())
    facts["decl_rows_000"] = int((rows.fipsCountyCode == "000").sum())

    # county display names: prefer county-level rows (placeCode 99xxx); independent
    # cities (e.g. Winchester, VA) only appear as city rows, so fall back to those
    cty["countyName"] = cty.designatedArea.str.replace(r"\s*\(.*\)$", "", regex=True)
    first_mode = lambda s: s.mode().iat[0]
    county_names = (cty[cty.placeCode.str.startswith("99")].groupby("fips").countyName.agg(first_mode)
                    .combine_first(cty.groupby("fips").countyName.agg(first_mode)))

    state_fips = rows.groupby("state").fipsStateCode.agg(lambda s: s.mode().iat[0])
    check("state -> state FIPS mapping is 1:1",
          rows.groupby("state").fipsStateCode.nunique().max() == 1)

    facts["decl_unique"] = decl.disasterNumber.nunique()
    facts["decl_period"] = (decl.declarationDate.min().date(), decl.declarationDate.max().date())
    return rows, decl, decl_county, county_names, state_fips


# --------------------------------------------------------------------------- PA projects
def load_pa(decl, decl_county, state_fips):
    pa = pd.read_csv(RAW_PA, dtype=str, usecols=PA_COLS)
    facts["pa_raw_cols"] = len(pd.read_csv(RAW_PA, nrows=0).columns)
    for c in ["projectAmount", "federalShareObligated"]:
        pa[c] = pd.to_numeric(pa[c])
    raw_n, raw_dmg, raw_fed = len(pa), pa.projectAmount.sum(), pa.federalShareObligated.sum()
    facts.update(pa_rows=raw_n, pa_damage=raw_dmg, pa_federal=raw_fed)
    check("gmProjectId is a unique key of table_1", pa.gmProjectId.is_unique)

    # many projects -> one declaration; declaration table is the single source for
    # type / incident / dates / state (PA's own incidentType is inconsistent with it)
    keep = ["disasterNumber", "state", "declarationType", "disasterGroup", "isCovid", "year", "month"]
    pa = pa.merge(decl[keep], on="disasterNumber", how="left", validate="many_to_one")
    check("every PA project joins to a declaration", pa.declarationType.notna().all())
    check("join keeps row count and $ sums",
          len(pa) == raw_n and np.isclose(pa.projectAmount.sum(), raw_dmg)
          and np.isclose(pa.federalShareObligated.sum(), raw_fed),
          f"({len(pa):,} rows, ${pa.projectAmount.sum()/1e9:,.2f}B / ${pa.federalShareObligated.sum()/1e9:,.2f}B)")

    mislabeled = pa.stateAbbreviation != pa.state
    facts["pa_state_mismatch"] = int(mislabeled.sum())
    facts["pa_state_mismatch_detail"] = (pa.loc[mislabeled, ["stateAbbreviation", "state"]]
                                         .value_counts().to_dict())
    facts["pa_state_code_missing"] = int((pa.stateNumberCode == "0").sum())

    # geographic level of each project
    statewide = pa.county.eq("Statewide")
    no_county = pa.county.isna() | pa.countyCode.eq("0")
    pa["geoLevel"] = np.select([statewide, no_county], ["statewide", "no_county"], "county")
    pa["fips"] = np.where(pa.geoLevel == "county",
                          pa.state.map(state_fips) + pa.countyCode.str.zfill(3), None)
    for lvl in ["statewide", "no_county"]:
        m = pa.geoLevel == lvl
        facts[f"pa_{lvl}_rows"] = int(m.sum())
        facts[f"pa_{lvl}_damage_share"] = pa.loc[m, "projectAmount"].sum() / raw_dmg

    # county FIPS of the project should be one of the counties designated for that disaster
    c = pa[pa.geoLevel == "county"]
    designated = pd.MultiIndex.from_frame(decl_county)
    hit = pd.MultiIndex.from_frame(c[["disasterNumber", "fips"]]).isin(designated)
    facts["pa_fips_designated_rows"] = hit.mean()
    facts["pa_fips_designated_damage"] = c.loc[hit, "projectAmount"].sum() / c.projectAmount.sum()
    check("county projects whose FIPS is designated in that disaster >= 98%", hit.mean() >= 0.98,
          f"({hit.mean():.2%} of rows)")

    pa["isAdjustment"] = (pa.projectAmount <= 0) | (pa.federalShareObligated < 0)
    facts["pa_adjust_rows"] = int(pa.isAdjustment.sum())
    facts["pa_adjust_net"] = pa.loc[pa.isAdjustment, "projectAmount"].sum()
    facts["pa_unique_disasters"] = pa.disasterNumber.nunique()
    facts["pa_unique_counties"] = pa.fips.nunique()
    return pa


# --------------------------------------------------------------------------- aggregation
def money(g):
    return g.agg(nProjects=("gmProjectId", "size"), damage=("projectAmount", "sum"),
                 federal=("federalShareObligated", "sum"), nAdjustments=("isAdjustment", "sum"))


def funding_ratio(damage, federal):
    ratio = federal / damage.where(damage > 0)
    ok = (damage >= MIN_DAMAGE_FOR_RATIO) & ratio.between(*RATIO_RANGE)
    return ratio.where(ok)


def build_tables(decl, decl_county, county_names, pa, state_fips):
    t = {}
    t["declarations"] = decl.assign(
        declarationDate=decl.declarationDate.dt.date, incidentBeginDate=decl.incidentBeginDate.dt.date,
        partialYear=decl.year.eq(PARTIAL_YEAR))
    t["group_mapping"] = (pd.Series(GROUP_OF, name="disasterGroup").rename_axis("incidentType")
                          .reset_index().assign(groupHebrew=lambda d: d.disasterGroup.map(GROUP_HE)))

    # ---- yearly (main question + sub-question a)
    t["decl_yearly"] = decl.groupby(["year"] + FILTER_DIMS).size().rename("nDeclarations").reset_index()
    t["pa_yearly"] = money(pa.groupby(["year"] + FILTER_DIMS)).reset_index()

    years = pd.RangeIndex(decl.year.min(), decl.year.max() + 1, name="year")
    y = decl.pivot_table(index="year", columns="declarationType", values="disasterNumber",
                         aggfunc="count").reindex(years).fillna(0).astype(int).add_prefix("n")
    y.insert(0, "nDeclarations", y.sum(axis=1))
    y["nDeclarationsExCovid"] = decl[~decl.isCovid].groupby("year").size().reindex(years, fill_value=0)
    for suffix, part in [("", pa), ("ExCovid", pa[~pa.isCovid])]:
        s = part.groupby("year")[["projectAmount", "federalShareObligated"]].sum().reindex(years)
        y["damage" + suffix] = s.projectAmount
        y["federal" + suffix] = s.federalShareObligated
        y["federalShare" + suffix] = s.federalShareObligated / s.projectAmount
    # share of PA-eligible major disasters (DR) that actually have projects in table_1
    eligible = decl[decl.declarationType.eq("DR") & decl.paProgramDeclared]
    y["paCoverage"] = eligible.groupby("year").hasPA.mean().reindex(years)
    y["partialYear"] = y.index == PARTIAL_YEAR
    y["fundingIncomplete"] = y.index >= FUNDING_INCOMPLETE_FROM
    y["moneyReliable"] = (y.index >= MONEY_FROM) & ~y.fundingIncomplete
    t["yearly_combined"] = y.reset_index()

    # ---- monthly (sub-question b): month of incident begin
    t["decl_monthly"] = decl.groupby(["month"] + FILTER_DIMS).size().rename("nDeclarations").reset_index()
    t["pa_monthly"] = money(pa.groupby(["month"] + FILTER_DIMS)).reset_index()

    # ---- counties (sub-question c)
    dc = decl_county.merge(decl[["disasterNumber", "year"] + FILTER_DIMS], on="disasterNumber")
    cnt_long = (dc[dc.year >= 1998].groupby(["fips"] + FILTER_DIMS).size()
                .rename("nDeclarations"))
    pc = pa[pa.geoLevel == "county"]
    t["county_long"] = (money(pc.groupby(["fips"] + FILTER_DIMS))
                        .join(cnt_long, how="outer").fillna(0).reset_index())

    # index = every county that was declared OR received PA money (no silent drops)
    all_fips = pd.Index(dc.fips.unique()).union(pc.fips.unique()).rename("fips")
    cc = pd.DataFrame({
        "nDeclarationsAll": dc.groupby("fips").size(),
        "nDeclarationsSince1998": dc[dc.year >= 1998].groupby("fips").size(),
    }).reindex(all_fips)
    orphan = pc[~pc.fips.isin(dc.fips)]
    facts["pa_orphan_fips"] = (orphan.fips.nunique(), len(orphan), orphan.projectAmount.sum())
    for suffix, part in [("", pc), ("ExCovid", pc[~pc.isCovid])]:
        s = part.groupby("fips")[["projectAmount", "federalShareObligated"]].sum()
        cc["damage" + suffix] = s.projectAmount
        cc["federal" + suffix] = s.federalShareObligated
        cc["fundingRatio" + suffix] = funding_ratio(cc["damage" + suffix], cc["federal" + suffix])
        med = cc["fundingRatio" + suffix].median()
        cc["ratioMinusMedian" + suffix] = cc["fundingRatio" + suffix] - med
        facts["median_ratio" + suffix] = med
    cc = cc.rename_axis("fips").reset_index()
    cc.insert(1, "stateFips", cc.fips.str[:2])
    cc.insert(2, "countyName", cc.fips.map(county_names))
    cc[["nDeclarationsAll", "nDeclarationsSince1998"]] = cc[["nDeclarationsAll", "nDeclarationsSince1998"]].fillna(0).astype(int)
    t["county_combined"] = cc

    # ---- states (sub-question c, includes statewide + no-county money)
    st = pa.pivot_table(index="state", columns="geoLevel", values="projectAmount", aggfunc="sum", fill_value=0)
    st = st.add_prefix("damage_")
    st["damage"] = pa.groupby("state").projectAmount.sum()
    st["federal"] = pa.groupby("state").federalShareObligated.sum()
    st["federalExCovid"] = pa[~pa.isCovid].groupby("state").federalShareObligated.sum()
    st["damageExCovid"] = pa[~pa.isCovid].groupby("state").projectAmount.sum()
    st["fundingRatio"] = funding_ratio(st.damage, st.federal)
    st["fundingRatioExCovid"] = funding_ratio(st.damageExCovid, st.federalExCovid)
    st["nDeclarationsSince1998"] = decl[decl.year >= 1998].groupby("state").size()
    st["nDeclarationsAll"] = decl.groupby("state").size()
    t["state_funding"] = st.fillna({"nDeclarationsSince1998": 0}).reset_index()
    t.update(build_dashboard_tables(decl, dc, pc, pa, county_names, state_fips))
    return t


def build_dashboard_tables(decl, dc, pc, pa, county_names, state_fips):
    """Finer tables for the Streamlit dashboard: dashboard/data.py filters them by year + FILTER_DIMS."""
    t = {"pa_year_month": money(pa.groupby(["year", "month"] + FILTER_DIMS)).reset_index()}
    keys = ["fips", "year"] + FILTER_DIMS
    counts = {"nProjects": int, "nAdjustments": int, "nDeclarations": int}
    t["county_year"] = (money(pc.groupby(keys)).join(dc.groupby(keys).size().rename("nDeclarations"), how="outer")
                        .fillna(0).astype(counts).reset_index())
    t["state_year"] = money(pa.groupby(["state", "year", "geoLevel"] + FILTER_DIMS)).reset_index()
    info = ["disasterNumber", "declarationTitle", "year", "declarationType", "disasterGroup", "isCovid", "incidentType"]
    t["county_disaster"] = (money(pc.groupby(["fips", "disasterNumber"])).reset_index()
                            .merge(decl[info], on="disasterNumber", how="left", validate="many_to_one"))
    fips = pd.Series(t["county_year"].fips.unique(), name="fips")
    state_of = pd.Series(state_fips.index, index=state_fips.values)    # 2-digit state FIPS -> "TX"
    t["county_lookup"] = pd.DataFrame({"fips": fips, "state": fips.str[:2].map(state_of),
                                       "countyName": fips.map(county_names)})
    return t


# --------------------------------------------------------------------------- facts for the report
def key_facts(decl, pa, t):
    y = t["yearly_combined"].set_index("year")
    by_type = decl.pivot_table(index="year", columns="declarationType", values="disasterNumber", aggfunc="count").fillna(0)
    by_type = by_type.reindex(range(1953, 2027), fill_value=0)
    facts["avg_per_year_1950s"] = by_type.loc[1953:1959].mean()
    facts["avg_per_year_2010s"] = by_type.loc[2010:2019].mean()
    facts["first_FM_year"] = int(decl.loc[decl.declarationType == "FM", "year"].min())
    facts["first_EM_year"] = int(decl.loc[decl.declarationType == "EM", "year"].min())

    cov = pa[pa.isCovid]
    facts["covid_damage"] = cov.projectAmount.sum()
    facts["covid_damage_2020_share"] = cov.loc[cov.year == 2020, "projectAmount"].sum() / cov.projectAmount.sum()
    ex = pa[~pa.isCovid]
    tot_ex = ex.projectAmount.sum()
    facts["exCovid_damage"] = tot_ex
    facts["exCovid_group_share"] = (ex.groupby("disasterGroup").projectAmount.sum() / tot_ex).sort_values(ascending=False)
    yr = ex.groupby("year").projectAmount.sum()
    facts["exCovid_top_years"] = (yr / tot_ex).sort_values(ascending=False).head(5)
    facts["exCovid_share_2005_2012_2017"] = yr.loc[[2005, 2012, 2017]].sum() / tot_ex

    def share(a, b):
        s = ex[(ex.year >= a) & (ex.year <= b)]
        return s.federalShareObligated.sum() / s.projectAmount.sum()
    facts["fed_share_1999_2009"] = share(MONEY_FROM, 2009)
    facts["fed_share_2010_2017"] = share(2010, 2017)
    facts["fed_share_2018_2023"] = share(2018, 2023)
    facts["pa_coverage"] = y.paCoverage.loc[[1998, 1999, 2023, 2024, 2025, 2026]]
    facts["pa_1998"] = (int(pa.loc[pa.year == 1998, "disasterNumber"].nunique()),
                        pa.loc[pa.year == 1998, "projectAmount"].sum())

    full = y.loc[MONEY_FROM:2023]
    facts["spearman_decl_vs_damage"] = full.nDeclarationsExCovid.corr(full.damageExCovid, method="spearman")
    facts["spearman_share_vs_damage"] = full.federalShareExCovid.corr(full.damageExCovid, method="spearman")
    facts["spearman_share_vs_year"] = pd.Series(full.index, index=full.index).corr(full.federalShareExCovid, method="spearman")

    m = ex.groupby("month").projectAmount.sum()
    facts["exCovid_month_share"] = (m / m.sum()).sort_values(ascending=False)
    dm = decl[~decl.isCovid].groupby(["disasterGroup", "month"]).size()
    facts["peak_month_by_group"] = dm.groupby(level=0).idxmax().map(lambda t_: t_[1])

    cc = t["county_combined"]
    facts["counties_with_money"] = int(cc.damage.notna().sum())
    facts["counties_ratio_valid"] = int(cc.fundingRatio.notna().sum())
    pc = pa[pa.geoLevel == "county"]
    top = cc.dropna(subset=["fundingRatio"]).nlargest(15, "fundingRatio")
    dom = (pc.groupby(["fips", "disasterNumber"]).federalShareObligated.sum().reset_index()
           .sort_values("federalShareObligated").drop_duplicates("fips", keep="last")
           .merge(decl[["disasterNumber", "declarationTitle", "year"]], on="disasterNumber"))
    facts["top15_ratio"] = top.merge(dom[["fips", "disasterNumber", "declarationTitle", "year"]], on="fips")[
        ["fips", "countyName", "fundingRatio", "damage", "disasterNumber", "declarationTitle", "year"]]


def cardinality_table(decl_rows, decl, pa, t):
    rows = [
        ("table_2", "disasterNumber", "categorical (key / FK)", f"{decl.disasterNumber.nunique():,} declarations"),
        ("table_2", "declarationType", "categorical", ", ".join(f"{k}={v:,}" for k, v in decl.declarationType.value_counts().items())),
        ("table_2", "incidentType", "categorical", f"{decl.incidentType.nunique()} types -> {decl.disasterGroup.nunique()} groups"),
        ("table_2", "declarationDate", "ordered, quantitative (time)", f"{decl.declarationDate.min().date()} .. {decl.declarationDate.max().date()} ({decl.year.nunique()} years)"),
        ("table_2", "incidentBeginDate", "ordered, cyclic (month)", f"{decl.incidentBeginDate.min().date()} .. {decl.incidentBeginDate.max().date()}"),
        ("table_2", "state", "categorical (spatial)", f"{decl_rows.state.nunique()} states/territories"),
        ("table_2", "fipsStateCode+fipsCountyCode", "categorical (spatial key)", f"{(decl_rows.fipsStateCode + decl_rows.fipsCountyCode)[decl_rows.fipsCountyCode != '000'].nunique():,} county FIPS"),
        ("table_1", "projectAmount", "quantitative (USD)", f"{pa.projectAmount.min():,.0f} .. {pa.projectAmount.max():,.0f}; sum {pa.projectAmount.sum()/1e9:,.1f}B"),
        ("table_1", "federalShareObligated", "quantitative (USD)", f"{pa.federalShareObligated.min():,.0f} .. {pa.federalShareObligated.max():,.0f}; sum {pa.federalShareObligated.sum()/1e9:,.1f}B"),
        ("table_1", "county / countyCode", "categorical (spatial)", f"{pa.fips.nunique():,} county FIPS + 'Statewide' + missing"),
        ("table_1", "disasterNumber", "categorical (FK)", f"{pa.disasterNumber.nunique():,} declarations with PA projects"),
    ]
    return pd.DataFrame(rows, columns=["table", "column", "type", "cardinality / range"])


def write_profile(decl_rows, decl, pa, t):
    f = facts
    L = ["# Data profile (auto-generated by `src/prepare_data.py`)", "",
         "Do not edit by hand. Re-run the script after downloading new data.", "",
         "## 1. Raw tables", "",
         f"- **table_2.csv** Disaster Declarations Summaries v2: {f['decl_rows']:,} rows x {f['decl_raw_cols']} columns; "
         f"{f['decl_unique']:,} unique declarations; declared {f['decl_period'][0]} .. {f['decl_period'][1]}.",
         f"- **table_1.csv** PA Funded Projects Details v2: {f['pa_rows']:,} rows x {f['pa_raw_cols']} columns; "
         f"{f['pa_unique_disasters']:,} declarations; projectAmount ${f['pa_damage']/1e9:,.2f}B, "
         f"federalShareObligated ${f['pa_federal']/1e9:,.2f}B.", "",
         "## 2. Columns used + cardinality", "", md_table(cardinality_table(decl_rows, decl, pa, t)), "",
         "## 3. Sanity checks", ""]
    L += [f"- {'OK' if ok else '**FAIL**'}: {name} {detail}" for name, ok, detail in checks]
    L += ["", "## 4. Cleaning findings", "",
          f"- table_2 rows with county code 000 (statewide or tribal area, no county): {f['decl_rows_000']:,}.",
          f"- table_2 rows that repeat a (declaration, county FIPS) pair (cities/wards inside a county): {f['decl_rows_dup_fips']:,} -> counted once.",
          f"- PA rows whose stateAbbreviation differs from the declaration's state: {f['pa_state_mismatch']:,} {f['pa_state_mismatch_detail']} "
          f"(Yap/Micronesia projects labelled CA) -> state taken from the declaration.",
          f"- PA rows with stateNumberCode = 0: {f['pa_state_code_missing']:,}.",
          f"- PA 'Statewide' projects: {f['pa_statewide_rows']:,} rows, {f['pa_statewide_damage_share']:.1%} of damage -> state level.",
          f"- PA projects with no county (county empty, countyCode 0): {f['pa_no_county_rows']:,} rows, {f['pa_no_county_damage_share']:.1%} of damage -> state level.",
          f"- County projects whose FIPS is a designated county of the same declaration: {f['pa_fips_designated_rows']:.2%} of rows, {f['pa_fips_designated_damage']:.2%} of damage.",
          f"- PA county FIPS never designated in table_2: {f['pa_orphan_fips'][0]} FIPS, {f['pa_orphan_fips'][1]:,} rows, ${f['pa_orphan_fips'][2]/1e6:,.1f}M (kept in county tables, no name).",
          f"- Zero/negative (adjustment) projects: {f['pa_adjust_rows']:,}; net projectAmount ${f['pa_adjust_net']/1e6:,.1f}M -> kept and flagged.",
          f"- Counties with PA money: {f['counties_with_money']:,}; with a valid funding ratio (damage >= $1M, ratio in [0.25, 1]): {f['counties_ratio_valid']:,}.",
          "", "## 5. Key facts (verify the proposal's numbers)", "",
          "Average declarations per year:", "",
          md_table(pd.DataFrame({"1953-1959": f["avg_per_year_1950s"], "2010-2019": f["avg_per_year_2010s"]}).T
                   .assign(total=lambda d: d.sum(axis=1)).reset_index(names="period"), "{:,.1f}"), "",
          f"- First EM declaration: {f['first_EM_year']}; first FM declaration: {f['first_FM_year']}.",
          f"- FM share of 2010-2019 declarations: {f['avg_per_year_2010s'].get('FM', 0) / f['avg_per_year_2010s'].sum():.1%}.",
          f"- COVID-19 damage: ${f['covid_damage']/1e9:,.1f}B ({f['covid_damage']/f['pa_damage']:.1%} of all damage); {f['covid_damage_2020_share']:.1%} of it declared in 2020.",
          f"- Damage excluding COVID: ${f['exCovid_damage']/1e9:,.1f}B. 2005+2012+2017 = {f['exCovid_share_2005_2012_2017']:.1%} of it.",
          f"- PA coverage (share of PA-eligible DR declarations that have projects): "
          + ", ".join(f"{yr}: {v:.0%}" for yr, v in f["pa_coverage"].items())
          + f". 1998 holds only {f['pa_1998'][0]} declaration(s), ${f['pa_1998'][1]/1e6:,.1f}M -> money series starts in {MONEY_FROM}.",
          f"- Federal share excl. COVID: {MONEY_FROM}-2009 {f['fed_share_1999_2009']:.1%}, 2010-2017 {f['fed_share_2010_2017']:.1%}, 2018-2023 {f['fed_share_2018_2023']:.1%}.",
          f"- Median county funding ratio: {f['median_ratio']:.3f} (excl. COVID {f['median_ratioExCovid']:.3f}).",
          f"- Spearman {MONEY_FROM}-2023 excl. COVID: declarations vs damage {f['spearman_decl_vs_damage']:.2f}; "
          f"federal share vs damage {f['spearman_share_vs_damage']:.2f}; federal share vs year {f['spearman_share_vs_year']:.2f}.",
          "", "Damage share by disaster group (excl. COVID):", "",
          md_table(f["exCovid_group_share"].rename("share").reset_index(), "{:.1%}"), "",
          "Top-5 years by damage share (excl. COVID):", "",
          md_table(f["exCovid_top_years"].rename("share").reset_index(), "{:.1%}"), "",
          "Damage share by incident-begin month (excl. COVID):", "",
          md_table(f["exCovid_month_share"].rename("share").reset_index(), "{:.1%}"), "",
          "Peak month (most declarations, excl. COVID) per disaster group:", "",
          md_table(f["peak_month_by_group"].rename("peakMonth").reset_index()), "",
          "Top-15 counties by funding ratio and the declaration that brought them the most federal money:", "",
          md_table(f["top15_ratio"].assign(damage=lambda d: d.damage / 1e6).rename(columns={"damage": "damage_$M"}), "{:,.3f}"), "",
          "## 6. Output files (data/processed)", ""]
    L += [f"- `{name}.csv`: {len(df):,} rows x {df.shape[1]} columns" for name, df in t.items()]
    PROFILE_MD.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_MD.write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    decl_rows, decl, decl_county, county_names, state_fips = load_declarations()
    pa = load_pa(decl, decl_county, state_fips)
    decl["hasPA"] = decl.disasterNumber.isin(pa.disasterNumber)
    t = build_tables(decl, decl_county, county_names, pa, state_fips)

    # summary tables must add up to the raw totals
    check("pa_yearly sums == raw sums", np.isclose(t["pa_yearly"].damage.sum(), facts["pa_damage"])
          and np.isclose(t["pa_yearly"].federal.sum(), facts["pa_federal"]))
    check("pa_monthly sums == raw sums", np.isclose(t["pa_monthly"].damage.sum(), facts["pa_damage"]))
    st, cl = t["state_funding"], t["county_long"]
    check("state_funding sums == raw sums", np.isclose(st.damage.sum(), facts["pa_damage"]))
    check("county + statewide + no_county == raw sums",
          np.isclose(cl.damage.sum() + st.damage_statewide.sum() + st.damage_no_county.sum(), facts["pa_damage"]))
    check("decl_yearly counts == unique declarations", t["decl_yearly"].nDeclarations.sum() == facts["decl_unique"])
    check("county_combined sums == county_long sums",
          np.isclose(t["county_combined"].damage.sum(), cl.damage.sum()))

    # dashboard tables (build_dashboard_tables) must add up to the same totals
    def same_sums(df, damage, federal):
        return np.isclose(df.damage.sum(), damage) and np.isclose(df.federal.sum(), federal)
    raw, cty = (facts["pa_damage"], facts["pa_federal"]), (cl.damage.sum(), cl.federal.sum())
    cy, lk = t["county_year"], t["county_lookup"]
    check("pa_year_month sums == raw sums", same_sums(t["pa_year_month"], *raw))
    check("state_year sums == raw sums", same_sums(t["state_year"], *raw))
    check("county_year sums == county_long sums", same_sums(cy, *cty))
    check("county_year declarations since 1998 == county_long declarations",
          cy.loc[cy.year >= 1998, "nDeclarations"].sum() == cl.nDeclarations.sum())
    check("county_disaster sums == county_long sums", same_sums(t["county_disaster"], *cty))
    check("every county_year fips has a county_lookup row with a state",
          cy.fips.isin(lk.fips).all() and lk.state.notna().all() and lk.fips.is_unique)

    key_facts(decl, pa, t)
    for name, df in t.items():
        df.to_csv(OUT / f"{name}.csv", index=False, float_format="%.4f", encoding="utf-8")
    write_profile(decl_rows, decl, pa, t)
    failed = [c for c in checks if not c[1]]
    print(f"\nWrote {len(t)} tables to {OUT} and {PROFILE_MD}. Failed checks: {len(failed)}")


if __name__ == "__main__":
    main()
