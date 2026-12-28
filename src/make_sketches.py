"""Low-fidelity sketches for Part 3 (alternative designs), drawn from data/processed.

Run: python src/make_sketches.py  ->  report/sketches/*.png
Sketches only: maps use a state tile grid as a stand-in for the county polygons of the final design.
"""
from pathlib import Path
import warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import logging
warnings.filterwarnings("ignore")  # xkcd font fallback warnings
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data" / "processed"
OUT = ROOT / "report" / "sketches"
OUT.mkdir(parents=True, exist_ok=True)
plt.xkcd(scale=0.6, length=120, randomness=2)

GROUPS = ["Hurricane/Tropical", "Severe Storm", "Flood", "Winter", "Fire", "Geologic", "Biological", "Other"]
GCOL = dict(zip(GROUPS, ["#1f77b4", "#ff7f0e", "#2ca02c", "#9467bd", "#d62728", "#8c564b", "#7f7f7f", "#bcbd22"]))
B = 1e9

yc = pd.read_csv(P / "yearly_combined.csv")
pa_y = pd.read_csv(P / "pa_yearly.csv")
d_m = pd.read_csv(P / "decl_monthly.csv")
pa_m = pd.read_csv(P / "pa_monthly.csv")
cty = pd.read_csv(P / "county_combined.csv", dtype={"fips": str})
st = pd.read_csv(P / "state_funding.csv")
money = yc[yc.moneyReliable.astype(str) == "True"]

# shortcut: approximate state tile grid (col,row); final design uses Census county polygons.
TILES = {"AK": (0, 0), "ME": (11, 0), "VT": (10, 1), "NH": (11, 1),
         "WA": (1, 2), "ID": (2, 2), "MT": (3, 2), "ND": (4, 2), "MN": (5, 2), "IL": (6, 2), "WI": (7, 2), "MI": (8, 2), "NY": (9, 2), "RI": (10, 2), "MA": (11, 2),
         "OR": (1, 3), "NV": (2, 3), "WY": (3, 3), "SD": (4, 3), "IA": (5, 3), "IN": (6, 3), "OH": (7, 3), "PA": (8, 3), "NJ": (9, 3), "CT": (10, 3),
         "CA": (1, 4), "UT": (2, 4), "CO": (3, 4), "NE": (4, 4), "MO": (5, 4), "KY": (6, 4), "WV": (7, 4), "VA": (8, 4), "MD": (9, 4), "DE": (10, 4),
         "AZ": (2, 5), "NM": (3, 5), "KS": (4, 5), "AR": (5, 5), "TN": (6, 5), "NC": (7, 5), "SC": (8, 5), "DC": (9, 5),
         "OK": (4, 6), "LA": (5, 6), "MS": (6, 6), "AL": (7, 6), "GA": (8, 6),
         "HI": (0, 7), "TX": (4, 7), "FL": (9, 7), "PR": (11, 7)}


def save(fig, name, title):
    fig.suptitle(title, fontsize=13)
    fig.tight_layout()
    fig.savefig(OUT / name, dpi=110)
    plt.close(fig)
    print("wrote", name)


# ---------- View 1: T1 + T3 ----------
fig, ax = plt.subplots(3, 1, figsize=(9, 7.5), sharex=True, gridspec_kw={"height_ratios": [1.3, 1, 0.8]})
ax[0].bar(yc.year, yc.nDR, color="#4c72b0", label="DR")
ax[0].bar(yc.year, yc.nEM, bottom=yc.nDR, color="#55a868", label="EM")
ax[0].bar(yc.year, yc.nFM, bottom=yc.nDR + yc.nEM, color="#c44e52", label="FM")
ax[0].set_ylabel("number of declarations")
ax[0].legend(loc="upper left", frameon=False, ncol=3)
ax[1].fill_between(money.year, money.damageExCovid / B, color="#dd8452", alpha=0.5)
ax[1].plot(money.year, money.federalExCovid / B, color="#8c2d04")
ax[1].text(2005, money.damageExCovid.max() / B * 0.85, "damage", color="#dd8452")
ax[1].text(2013, money.damageExCovid.max() / B * 0.45, "federal", color="#8c2d04")
ax[1].set_ylabel("$ billions")
ax[2].plot(money.year, money.federalShareExCovid, color="#333333", marker="o", ms=3)
ax[2].axhline(0.75, ls="--", color="grey", lw=1)
ax[2].text(1955, 0.76, "75% standard cost share", fontsize=8, color="grey")
ax[2].set_ylabel("federal share")
ax[2].set_xlabel("year  (brush here -> filters all views)")
save(fig, "v1a_aligned_timelines.png", "1A: Aligned timelines (T1, T3)")

fig, ax = plt.subplots(1, 2, figsize=(11, 4.8))
base = money[(money.year >= 1999) & (money.year <= 2003)]
for col, lab, c in (("nDeclarationsExCovid", "declarations", "#4c72b0"), ("damageExCovid", "damage", "#dd8452"), ("federalExCovid", "federal", "#8c2d04")):
    idx = money[col] / base[col].mean() * 100
    ax[0].plot(money.year, idx, color=c)
    ax[0].text(money.year.iloc[-1] + 0.3, idx.iloc[-1] * {"damage": 0.75}.get(lab, 1.15 if lab == "federal" else 1), lab, color=c, fontsize=9, va="center")
ax[0].set_yscale("log")
ax[0].axhline(100, color="grey", lw=1, ls="--")
ax[0].set_ylabel("index (1999-2003 = 100, log)")
ax[0].set_xlabel("year")
ax[0].set_title("T1: relative change on one scale", fontsize=10)
m = money.dropna(subset=["damageExCovid", "federalShareExCovid"])
ax[1].plot(m.damageExCovid / B, m.federalShareExCovid, color="lightgrey", lw=1, zorder=1)
sc = ax[1].scatter(m.damageExCovid / B, m.federalShareExCovid, c=m.year, cmap="viridis", s=35, zorder=2)
for _, r in m[m.year.isin([1999, 2005, 2012, 2017, 2023])].iterrows():
    ax[1].annotate(int(r.year), (r.damageExCovid / B, r.federalShareExCovid), fontsize=8, xytext=(4, 4), textcoords="offset points")
ax[1].set_xscale("log")
ax[1].set_xlabel("damage per year ($B, log)")
ax[1].set_ylabel("federal share")
ax[1].set_title("T3: share vs severity, path = time", fontsize=10)
fig.colorbar(sc, ax=ax[1], label="year")
save(fig, "v1b_index_and_connected_scatter.png", "1B: Index chart + connected scatterplot (T1, T3)")

# ---------- View 2: T2 ----------
py = pa_y[(pa_y.year >= 1999) & (pa_y.year <= 2023)].groupby(["year", "disasterGroup"]).damage.sum().unstack(fill_value=0)
py = py[[g for g in GROUPS if g in py.columns]]
fig, ax = plt.subplots(figsize=(10, 4.8))
bottom = np.zeros(len(py))
for g in py.columns:
    ax.bar(py.index, py[g] / B, bottom=bottom, color=GCOL[g], label=g)
    bottom += py[g].values / B
ax.set_xlabel("year"); ax.set_ylabel("damage ($B)"); ax.set_ylim(0, 130)
ax.legend(fontsize=7, frameon=False, ncol=2)
ax.annotate("COVID 2020\n(toggle off)", (2020, bottom[list(py.index).index(2020)]), xytext=(2009, 100), arrowprops=dict(arrowstyle="->"), fontsize=8)
save(fig, "v2a_stacked_bars.png", "2A: Stacked bars by disaster group (T2)")

fig, ax = plt.subplots(figsize=(10, 4))
mat = np.log10(py.T.clip(lower=1e6))
im = ax.imshow(mat, aspect="auto", cmap="Oranges")
ax.set_yticks(range(len(py.columns)), py.columns, fontsize=8)
ax.set_xticks(range(0, len(py), 2), py.index[::2], fontsize=8)
ax.set_xlabel("year"); ax.set_ylabel("disaster type")
fig.colorbar(im, ax=ax, label="log10 damage ($)")
save(fig, "v2b_year_group_heatmap.png", "2B: Year x group heatmap (T2)")

fig, ax = plt.subplots(figsize=(10, 4.6))
pg = py[[g for g in GROUPS if g in py.columns and g != "Biological"]] / B   # ex-COVID, as the default view
for i, g in enumerate(pg.columns):
    ax.scatter(pg.index, [i] * len(pg), s=(pg[g].clip(lower=0) / pg.to_numpy().max()) ** 0.6 * 800, color=GCOL[g])
for y in (2005, 2012, 2017):
    ax.text(y, -0.62, f"{y}\n${pg.loc[y].iloc[0]:.0f}B", ha="center", fontsize=8)
ax.set_yticks(range(len(pg.columns)), pg.columns, fontsize=8)
ax.set_ylim(len(pg.columns) - 0.5, -1.3)
ax.set_ylabel("disaster type")
ax.set_xlabel("year  (circle size = damage, softened scale + size key)")
save(fig, "v2c_circle_matrix.png", "2C: Year x group circle matrix (T2)")

# ---------- View 3: T4 + T5 ----------
dm = d_m.groupby(["disasterGroup", "month"]).nDeclarations.sum().unstack(fill_value=0).reindex(columns=range(1, 13), fill_value=0)
dm = dm.loc[[g for g in GROUPS if g in dm.index and g != "Biological"]]  # default view is ex-COVID
share = dm.div(dm.sum(axis=1), axis=0)
mdmg = pa_m[~pa_m.isCovid].groupby("month").damage.sum().reindex(range(1, 13), fill_value=0)
MON = list("JFMAMJJASOND")
fig, ax = plt.subplots(2, 1, figsize=(8, 6.5), gridspec_kw={"height_ratios": [2, 1]}, sharex=True)
im = ax[0].imshow(share, aspect="auto", cmap="Blues")
ax[0].set_yticks(range(len(share)), share.index, fontsize=8)
fig.colorbar(im, ax=ax[0], label="share of group's declarations")
ax[1].bar(range(12), mdmg / mdmg.sum() * 100, color="#dd8452")
ax[1].set_ylabel("% of damage\n(ex-COVID)")
ax[1].set_xticks(range(12), MON)
ax[0].set_ylabel("disaster type"); ax[1].set_xlabel("month")
save(fig, "v3a_month_heatmap.png", "3A: Month x group heatmap + damage bars (T4, T5)")

fig, axs = plt.subplots(2, 4, figsize=(11, 6), subplot_kw={"projection": "polar"})
theta = np.linspace(0, 2 * np.pi, 12, endpoint=False)
for a, g in zip(axs.flat, dm.index):
    a.bar(theta, share.loc[g], width=2 * np.pi / 12 * 0.9, color=GCOL[g])
    a.set_theta_zero_location("N"); a.set_theta_direction(-1)
    a.set_xticks(theta, MON, fontsize=7); a.set_yticks([])
    a.set_title(g, fontsize=9)
for a in axs.flat[len(dm):]:
    a.set_visible(False)
fig.text(0.88, 0.25, "angle = month\nbar length = % of\ngroup's declarations", ha="center", va="center", fontsize=9)
save(fig, "v3b_radial_small_multiples.png", "3B: Radial small multiples, Dec next to Jan (T4)")

SEASONS = {"Winter": [12, 1, 2], "Spring": [3, 4, 5], "Summer": [6, 7, 8], "Autumn": [9, 10, 11]}
fig, axs = plt.subplots(2, 4, figsize=(11, 6), sharey="row", gridspec_kw={"height_ratios": [2, 1]})
for (name, ms), top, low in zip(SEASONS.items(), *axs):
    top.barh(share.index, share[ms].sum(axis=1) * 100, color=[GCOL[g] for g in share.index])
    top.set_title(name, fontsize=11); top.set_xlim(0, 90); top.tick_params(labelsize=8)
    low.bar(range(3), mdmg[ms] / mdmg.sum() * 100, color="grey")
    low.set_xticks(range(3), [MON[m - 1] for m in ms])
axs[0, 0].invert_yaxis()
for top, low in axs.T:
    top.set_xlabel("% of group's declarations", fontsize=8); low.set_xlabel("month", fontsize=8)
axs[0, 0].set_ylabel("disaster type"); axs[1, 0].set_ylabel("% of damage")
save(fig, "v3c_season_columns.png", "3C: One column per season (T4, T5)")

# ---------- View 4: T6 + T7 ----------
st2 = st[st.state.isin(TILES)].set_index("state")
med = 0.752


def tile_map(ax, values, cmap, norm, label):
    for s, (c, r) in TILES.items():
        v = values.get(s, np.nan)
        col = "white" if pd.isna(v) else plt.get_cmap(cmap)(norm(v))
        ax.add_patch(plt.Rectangle((c, -r), 0.92, 0.92, color=col, ec="grey", lw=0.5))
        ax.text(c + 0.46, -r + 0.46, s, ha="center", va="center", fontsize=6)
    ax.set_xlim(-0.2, 12.2); ax.set_ylim(-7.2, 1.1); ax.axis("off")
    ax.set_title(label, fontsize=9)


fig = plt.figure(figsize=(12, 5.5))
a1, a2, a3 = fig.add_subplot(1, 3, 1), fig.add_subplot(1, 3, 2), fig.add_subplot(1, 3, 3)
tile_map(a1, np.log10(st2.federalExCovid), "YlOrRd", matplotlib.colors.Normalize(8, 11), "federal $ (log) - final: county polygons")
dev = (st2.fundingRatioExCovid - med)
tile_map(a2, dev, "RdBu", matplotlib.colors.TwoSlopeNorm(0, -0.25, 0.25), "toggle: ratio - median (diverging)")
top = st2.federalExCovid.sort_values().tail(12) / B
a3.barh(top.index, top.values, color="#c44e52")
for i, v in enumerate(top.values):
    a3.text(v, i, f" {v:.0f}", va="center", fontsize=7)
a3.set_xlabel("federal $B (ex-COVID)"); a3.set_ylabel("state"); a3.set_title("ranked states + county search box", fontsize=9)
save(fig, "v4a_choropleth_and_bars.png", "4A: Choropleth (switchable measure) + ranked bars (T6, T7)")

fig = plt.figure(figsize=(12, 5.5))
a1, a2 = fig.add_subplot(1, 2, 1), fig.add_subplot(1, 2, 2)
for s, (c, r) in TILES.items():
    a1.add_patch(plt.Rectangle((c, -r), 0.92, 0.92, fill=False, ec="lightgrey", lw=0.5))
    if s in st2.index:
        v = st2.loc[s]
        rad = np.sqrt(v.federalExCovid / st2.federalExCovid.max()) * 0.6
        col = plt.get_cmap("RdBu")(matplotlib.colors.TwoSlopeNorm(0, -0.25, 0.25)(v.fundingRatioExCovid - med))
        a1.add_patch(plt.Circle((c + 0.46, -r + 0.46), rad, color=col, ec="black", lw=0.4))
    a1.text(c + 0.46, -r + 0.05, s, ha="center", fontsize=5, color="grey")
a1.set_xlim(-0.2, 12.2); a1.set_ylim(-7.2, 1.1); a1.axis("off")
a1.set_title("circle area = federal $, color = ratio - median (blue = above)", fontsize=9)
c2 = cty[(cty.damageExCovid > 1e6) & cty.ratioMinusMedianExCovid.notna()]
a2.scatter(c2.damageExCovid, c2.ratioMinusMedianExCovid, c=c2.ratioMinusMedianExCovid, cmap="RdBu", vmin=-0.25, vmax=0.25, s=6, alpha=0.7)
a2.axhline(0, color="black", lw=1, ls="--")
a2.text(c2.damageExCovid.min(), 0.01, "median", fontsize=8)
a2.set_xscale("log")
a2.set_xlabel("county damage ($, log)"); a2.set_ylabel("funding ratio - median")
a2.set_title("counties: vertical distance = ratio outlier (hover = name + disaster)", fontsize=9)
save(fig, "v4b_symbol_map_and_scatter.png", "4B: Proportional symbols + county scatter (T6, T7)")
