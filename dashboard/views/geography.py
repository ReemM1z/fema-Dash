"""View 4 (T6, T7): where federal PA money goes, and which counties got more or less than usual
relative to their damage.

Alternative 4A - county choropleth with a measure switch, ranked state bars and a county search - plus
the linked county scatter from 4B (damage vs funding ratio minus the median). A box/lasso in the scatter
stores FIPS codes in st.session_state["selected_fips"]; the map outlines them and a table lists them.
Figure builders are pure (no Streamlit calls) so the tests can call them directly.
"""
import math
from functools import partial

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import data as D
from dashboard.config import (CONTEXT_COLOR, DIVERGING_RED_BLUE, FUNDING_INCOMPLETE_FROM,
                              GROUP_LABELS, INK, INK_2, MIN_DAMAGE_FOR_RATIO, MONEY_FROM, NO_DATA, RATIO_RANGE,
                              SEQUENTIAL_BLUE, SURFACE, base_layout, finding, fmt_money, style_axes)

MEASURE_FEDERAL, MEASURE_RATIO = "מימון פדרלי ($)", "יחס מימון ביחס לחציון"
RATIO_LIMIT = 0.3        # symmetric colour domain of ratioVsMedian (+-30 points); rarer extremes saturate
NEAR_MEDIAN = 0.1        # scatter points this close to the median are near-white: they get a gray ring
TOP_STATES = 15
CHART_HEIGHT = 440
SCATTER_SIZE, SCATTER_OPACITY = 6, 0.6   # ~2,400 counties: smaller, translucent points show the dense core
# WebGL (tile map) traces: SVG geo traces re-project all ~3,200 polygons on every wheel or drag step (~0.4 s).
# Plotly 7 dropped the *mapbox names; older Streamlit front ends only know those.
MAP = "mapbox" if hasattr(go, "Choroplethmapbox") else "map"
ChoroplethGL, LineGL = getattr(go, f"Choropleth{MAP}"), getattr(go, f"Scatter{MAP}")
US_SIZE, US_ZOOM, MAX_SCALE = (53, 32), 2.85, 20  # whole map in map degrees (width, height); zoom limit for DC
# shortcut: US_ZOOM is fixed (tile maps do not fit their container), set for a ~490 px column (1366 px screen)
US_VIEW = dict(center=dict(lon=0, lat=-0.5), zoom=US_ZOOM)
TRANSPARENT = [[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]]
LABEL_BG = "rgba(255,255,255,0.85)"   # SURFACE, translucent: labels stay legible over the points
OFF_MAP = {"PR", "VI", "GU", "AS", "MP", "FM", "MH", "PW"}   # outside the albers-usa projection
STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "PR": "Puerto Rico", "VI": "Virgin Islands",
    "GU": "Guam", "AS": "American Samoa", "MP": "N. Mariana Islands", "FM": "Micronesia",
    "MH": "Marshall Islands", "PW": "Palau",
}


def _rtl(s):
    """Plotly draws SVG text left-to-right; an RTL embedding keeps a mixed Hebrew line in reading order."""
    return f"‫{s}‬"


HOVER = "<b>%{customdata[1]}</b><br>" + "<br>".join(_rtl(s) for s in [
    "נזק משוער: %{customdata[2]}", "מימון פדרלי: %{customdata[3]}", "יחס מימון: %{customdata[4]}",
    "הכרזות: %{customdata[5]}", "האסון העיקרי: %{customdata[6]}"]) + "<extra></extra>"

INTRO = ("החלק הזה מראה לאן הגיע המימון הפדרלי לשיקום תשתיות ציבוריות {years}. הוא עונה על שתי שאלות: איפה "
         "התרכז הכסף, ואילו מחוזות קיבלו חלק פדרלי גבוה או נמוך מהרגיל ביחס לנזק שלהם, ובגלל איזה אסון.")
EXPLAIN_MAP = ("המתג מעל המפה בוחר מה היא צובעת: סכום המימון הפדרלי בכל מחוז, או יחס המימון שלו לעומת החציון "
               "של כל המחוזות. העמודות מדרגות את המדינות לפי כל המימון שקיבלו. המפה והעמודות מחוברות: לחיצה על עמודה "
               "ממקדת את המפה במדינה ומעמעמת את השאר, ולחיצה על מחוז מדגישה את עמודת המדינה שלו. חיפוש מחוז לפי שם מסמן אותו במפה "
               "ובגרף הפיזור, ופותח כרטיס עם האסונות שמסבירים את המימון שלו.")
EXPLAIN_SCATTER = ("כל נקודה היא מחוז. ציר X: הנזק המשוער במחוז (סקאלה לוגריתמית). ציר Y: יחס המימון שלו פחות "
                   "החציון ({median}), בנקודות אחוז, כך שהקו המקווקו הוא החציון. נקודה מעל הקו קיבלה חלק פדרלי גדול "
                   "מהרגיל, ונקודה מתחתיו חלק קטן מהרגיל. הצבעים כמו במפת יחס המימון, והריחוף מציג את האסון העיקרי "
                   "של המחוז. **לסימון מחוזות** גררו מלבן על הגרף, או בחרו לאסו בסרגל הכלים שמעליו: המחוזות "
                   "יקבלו מסגרת כהה במפה ויופיעו בטבלה מתחת לגרף.")


# ---------- formatting ----------

def _money(x):
    return "—" if x != x else "$0" if x == 0 else fmt_money(x)


def _md(s):
    """Escape '$' for st.markdown/st.caption: two dollar signs in one string render as LaTeX."""
    return s.replace("$", "\\$")


def _pts(d):
    """A ratio difference as signed percentage points: 0.134 -> '+13'."""
    v = round(d * 100)
    return "0" if v == 0 else f"{v:+d}"


def _pct(x):
    return "—" if x != x else f"{x:.0%}"


def _pow10(k):
    """Tick label for 10**k dollars, 3 <= k <= 11: 6 -> '$1M', 10 -> '$10B'."""
    return f"${10 ** (k % 3)}{'KMB'[k // 3 - 1]}"


def _years(f):
    y0, y1 = f.years
    return f"בשנת {y0}" if y0 == y1 else f"בשנים {y0}–{y1}"


def _state_label(code):
    return f"{STATE_NAMES.get(code, code)} ({code})"


def _top_disaster(df):
    return [f"{t} ({y:.0f})" if isinstance(t, str) else "—" for t, y in zip(df.topDisasterTitle, df.topDisasterYear)]


def _ratio_text(df):
    """Funding ratio with its distance from the median, or why it was not computed."""
    value = [f"{r:.0%} ({_pts(d)} נק׳ מהחציון)" if r == r else "" for r, d in zip(df.fundingRatio, df.ratioVsMedian)]
    return np.select([df.fundingRatio.notna(), ~(df.damage > 0), df.damage < MIN_DAMAGE_FOR_RATIO],
                     [value, "—", "לא מחושב: נזק קטן מ-$1M"], "לא מחושב: מחוץ לטווח 25%–100%")


def _customdata(df):
    """Hover fields per county: fips, label, damage, federal, ratio, declarations, top disaster."""
    return np.column_stack([df.fips, df.label, [_money(v) for v in df.damage], [_money(v) for v in df.federal],
                            _ratio_text(df), df.nDeclarations.fillna(0).astype(int), _top_disaster(df)])


def with_labels(cs):
    """county_stats plus the 'County, ST' label used by the search box and the tooltips."""
    return cs.assign(label=cs.countyName + ", " + cs.state)


# ---------- figure builders (pure) ----------

def _subset(by_id, ids):
    return {"type": "FeatureCollection", "features": [by_id[i] for i in ids]}


def _bbox(features):
    """Bounding box of county polygons: (lon, lat) minimum and maximum."""
    pts = np.concatenate([r for ft in features for r in D.county_rings(ft)])
    return pts.min(0), pts.max(0)


def _ring(feature):
    """(lon, lat) of a circle around a county, never smaller than ~10 px on the whole map."""
    lo, hi = _bbox([feature])
    (lon, lat), r = (lo + hi) / 2, max(0.65 * math.dist(lo, hi), 1)
    a = np.linspace(0, 2 * np.pi, 49)
    return lon + r * np.cos(a), lat + r * np.sin(a)


def focus_state(fig, geojson, labels, state):
    """Zooms the map to one state. The zoom lives in the figure because Streamlit rebuilds a changed chart, which
    drops whatever the reader zoomed with the wheel."""
    lo, hi = _bbox([ft for ft in geojson["features"] if labels.get(ft["id"], "").endswith(f", {state}")])
    lon, lat = (lo + hi) / 2
    scale = 0.8 * min(US_SIZE[0] / (hi[0] - lo[0]), US_SIZE[1] / (hi[1] - lo[1]))
    zoom = US_ZOOM + math.log2(min(max(scale, 1), MAX_SCALE))
    return fig.update_layout({MAP: dict(center=dict(lon=lon, lat=lat), zoom=zoom)})


def map_figure(cs, median, geojson, measure, labels, selected=(), searched=None):
    """County choropleth = map_base_figure + add_map_highlights (outlines for the brushed and searched counties)."""
    return add_map_highlights(map_base_figure(cs, median, geojson, measure, labels), geojson, selected, searched)


def map_base_figure(cs, median, geojson, measure, labels):
    """County choropleth without highlights. Every polygon is drawn once: counties without a value for the measure
    go to a neutral base trace, the rest to the data trace; state borders sit on top. This is the expensive part
    (~3,200 polygons), so render() caches it per filter and measure."""
    by_id = {ft["id"]: ft for ft in geojson["features"]}
    m = pd.DataFrame({"fips": list(by_id)}).merge(with_labels(cs), on="fips", how="left")
    m["label"] = m.label.fillna(m.fips.map(labels)).fillna(m.fips)
    if measure == MEASURE_RATIO:
        # NO_DATA (#f3f3f3) is the twin of the diverging midpoint (#efefef): a gray mesh keeps "no ratio" from
        # reading as "at the median", without the weight of a solid gray over the large western counties
        has, z, mesh = m.ratioVsMedian.notna(), m.ratioVsMedian, dict(color=CONTEXT_COLOR, width=0.4)
        ticks = [v / 10 for v in range(-3, 4)]
        text = [_pts(v) for v in ticks]
        text[0] = ("≤" if (z < -RATIO_LIMIT).any() else "") + text[0]
        text[-1] = ("≥" if (z > RATIO_LIMIT).any() else "") + text[-1]
        scale = dict(colorscale=DIVERGING_RED_BLUE, zmin=-RATIO_LIMIT, zmax=RATIO_LIMIT, zmid=0)
        title = [f"הפרש מהחציון ({_pct(median)})", "בנקודות אחוז"]
    else:
        has, mesh = m.federal > 0, None
        z = np.log10(m.federal.where(has))
        lo = max(3, math.floor(z[has].quantile(0.02))) if has.any() else 3      # $1K floor keeps _pow10 valid
        hi = max(z[has].max() if has.any() else 0, lo + 1)
        ticks = list(range(lo, math.floor(hi) + 1))
        text = [_pow10(k) for k in ticks]
        scale = dict(colorscale=SEQUENTIAL_BLUE, zmin=lo, zmax=hi)
        title = ["מימון פדרלי", "(סקאלה לוגריתמית)"]
    border = dict(color="rgba(255,255,255,0.35)", width=0.2)     # WebGL draws hairlines ~1 px: solid white washes out
    fig = go.Figure()
    base = m[~has]
    fig.add_trace(ChoroplethGL(
        geojson=_subset(by_id, base.fips), featureidkey="id", locations=base.fips, z=np.zeros(len(base)),
        zmin=0, zmax=1, colorscale=[[0, NO_DATA], [1, NO_DATA]], showscale=False, marker_line=mesh or border,
        customdata=_customdata(base), hovertemplate=HOVER, name="no-data"))
    if has.any():
        d = m[has]
        fig.add_trace(ChoroplethGL(
            geojson=_subset(by_id, d.fips), featureidkey="id", locations=d.fips, z=z[has], **scale,
            marker_line=border, customdata=_customdata(d), hovertemplate=HOVER, name="data",
            colorbar=dict(tickvals=ticks, ticktext=text, thickness=12, len=0.8, outlinewidth=0,
                          orientation="h", y=0, yanchor="top",       # below the map, which needs the full width
                          title=dict(text=_rtl(" ".join(title)), side="top"),
                          tickfont=dict(color=INK_2, size=12), title_font=dict(color=INK_2, size=12))))
    lon, lat = D.state_borders(geojson)
    fig.add_trace(LineGL(lon=lon, lat=lat, mode="lines", line=dict(color=SURFACE, width=1), hoverinfo="skip",
                         showlegend=False, name="states"))       # state borders for orientation
    fig.update_layout(**base_layout(height=CHART_HEIGHT, margin=dict(l=0, r=0, t=0, b=0)), hoverlabel_align="right")
    # white-bg: no tiles, no network; the bounds keep the reader from losing the map
    return fig.update_layout({MAP: dict(style="white-bg", bounds=dict(west=-60, east=60, south=-40, north=40),
                                        **US_VIEW)})


def add_map_highlights(fig, geojson, selected=(), searched=None):
    """Adds outlines for the brushed and the searched counties (and a ring on the searched one) to a base map."""
    by_id = {ft["id"]: ft for ft in geojson["features"]}
    for name, ids, width in [("selected", list(selected), 1.5), ("searched", [searched] if searched else [], 2.5)]:
        ids = [i for i in ids if i in by_id]
        if ids:
            fig.add_trace(ChoroplethGL(
                geojson=_subset(by_id, ids), featureidkey="id", locations=ids, z=np.zeros(len(ids)),
                colorscale=TRANSPARENT, showscale=False, marker_line=dict(color=INK, width=width),
                hoverinfo="skip", name=name))
    if searched in by_id:              # a ring finds a small county on a national map; white halo under ink
        lon, lat = _ring(by_id[searched])
        for name, color, width in [("search-halo", SURFACE, 6), ("search-ring", INK, 2.5)]:
            fig.add_trace(LineGL(lon=lon, lat=lat, mode="lines", line=dict(color=color, width=width),
                                 hoverinfo="skip", showlegend=False, name=name))
    return fig


@st.cache_data(show_spinner=False, max_entries=16)
def _cached_base_map(f, measure, _cs, _median, _labels):
    """The base choropleth per (filters, measure). _cs/_median/_labels follow from f, so they are not hashed."""
    return map_base_figure(_cs, _median, D.load_counties_geojson(), measure, _labels)


def _cached_map(f, measure, selected, searched, state, cs, median, labels):
    """Cached base map (a fresh copy per call) plus this run's highlights and state zoom."""
    geojson = D.load_counties_geojson()
    fig = add_map_highlights(_cached_base_map(f, measure, cs, median, labels), geojson, selected, searched)
    return dim_outside(focus_state(fig, geojson, labels, state), state) if state else fig


def dim_outside(fig, state, faded=0.25):
    """Linked view: counties outside the focused state fade (per-polygon opacity), so the state stands out."""
    for tr in fig.data:
        if tr.name in ("data", "no-data") and tr.customdata is not None:
            tr.marker.opacity = [1 if str(c[1]).endswith(f", {state}") else faded for c in tr.customdata]
    return fig


def _blues(values):
    """Light to dark blue by value, on the map's scale and, like the map, logarithmic (states span ~30x)."""
    from plotly.colors import sample_colorscale
    v = np.log10(np.asarray(values, dtype=float))
    span = v.max() - v.min() if len(v) else 0
    return sample_colorscale(SEQUENTIAL_BLUE, list(0.15 + 0.85 * (v - v.min()) / span) if span else [1.0] * len(v))


def state_bars_figure(ss, n=TOP_STATES, focus=None):
    """Ranked horizontal bars: the n states with the most federal money (Statewide money included). A focused state
    is outlined and the rest fade; one outside the top n is added as the bottom row, with its rank.
    customdata[2] is the state code, which the click callback reads."""
    ranked = ss[ss.federal > 0].reset_index(drop=True)
    top = ranked.head(n)
    names = [_state_label(s) for s in top.state]
    if focus is not None and focus not in set(top.state) and focus in set(ranked.state):
        rank = int(ranked.index[ranked.state == focus][0]) + 1
        top = pd.concat([top, ranked[ranked.state == focus]])
        names.append(f"{_state_label(focus)} · #{rank}")   # no Hebrew: Plotly SVG text is LTR
    top, names = top.iloc[::-1], names[::-1]          # largest on top
    focused = (top.state == focus).to_numpy()
    money = [_money(v) for v in top.federal]
    fig = go.Figure(go.Bar(
        x=top.federal, y=names, orientation="h", text=money,
        textposition="outside", cliponaxis=False, constraintext="none", textfont=dict(color=INK, size=12),
        marker=dict(color=_blues(top.federal), cornerradius=4, opacity=np.where(focused | (focus is None), 1, 0.3),
                    line=dict(color=INK, width=np.where(focused, 2, 0))),
        selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=1)),  # the focus does the emphasis
        customdata=np.column_stack([[_money(v) for v in top.damage], [_pct(v) for v in top.statewideShare],
                                    top.state]),
        hovertemplate="<b>%{y}</b><br>" + "<br>".join(_rtl(s) for s in [
            "מימון פדרלי: %{text}", "נזק משוער: %{customdata[0]}",
            "חלק ה-Statewide מהנזק: %{customdata[1]}"]) + "<extra></extra>"))
    fig.update_layout(**base_layout(height=CHART_HEIGHT, margin=dict(l=10, r=10, t=10, b=10), bargap=0.55,
                                    showlegend=False), hoverlabel_align="right")
    style_axes(fig)
    fig.update_xaxes(visible=False, range=[0, (top.federal.max() if len(top) else 1) * 1.18])
    fig.update_yaxes(showgrid=False, ticks="", tickfont=dict(color=INK, size=12))
    return fig


def scatter_figure(cs, median, selected=(), searched=None):
    """Linked view from 4B: one point per county with a funding ratio; x = damage (log), y = ratio minus
    the median. customdata[0] is the FIPS code, which the selection callback reads."""
    d = with_labels(cs.dropna(subset=["ratioVsMedian"]))
    d = d.iloc[d.ratioVsMedian.abs().argsort(kind="stable")]       # outliers drawn last, on top
    chosen = set(selected)
    picked = [i for i, f in enumerate(d.fips) if f in chosen]
    x0 = math.log10(MIN_DAMAGE_FOR_RATIO) - 0.05
    x1 = math.log10(max(d.damage.max(), 10 * MIN_DAMAGE_FOR_RATIO)) + 0.08 if len(d) else 9
    y0, y1 = RATIO_RANGE[0] - median - 0.03, RATIO_RANGE[1] - median + 0.03
    fig = go.Figure(go.Scatter(        # the median line as a trace: below the points on every plotly.js version
        x=[10 ** x0, 10 ** x1], y=[0, 0], mode="lines", line=dict(color=INK_2, width=1.5, dash="dash"),
        hoverinfo="skip", showlegend=False, name="median"))
    fig.add_trace(go.Scatter(
        x=d.damage, y=d.ratioVsMedian, mode="markers", customdata=_customdata(d), hovertemplate=HOVER,
        marker=dict(size=SCATTER_SIZE, opacity=SCATTER_OPACITY, color=d.ratioVsMedian, colorscale=DIVERGING_RED_BLUE,
                    cmin=-RATIO_LIMIT,
                    cmax=RATIO_LIMIT, line=dict(color=np.where(d.ratioVsMedian.abs() < NEAR_MEDIAN,
                                                               CONTEXT_COLOR, SURFACE), width=1)),
        selectedpoints=picked or None, selected=dict(marker=dict(opacity=1)),
        unselected=dict(marker=dict(opacity=0.12)), showlegend=False,
        name="counties"))
    label = dict(showarrow=False, bgcolor=LABEL_BG, borderpad=1)
    for _, r in d[d.fips != searched].nlargest(3, "damage").iterrows():   # direct labels: the largest damage
        fig.add_annotation(x=math.log10(r.damage), y=r.ratioVsMedian, text=r.label, xanchor="right", xshift=-7,
                           font=dict(color=INK_2, size=11), **label)
    row = d[d.fips == searched]
    if len(row):
        r = row.iloc[0]
        fig.add_trace(go.Scatter(
            x=row.damage, y=row.ratioVsMedian, mode="markers", customdata=row[["fips"]].to_numpy(),
            marker=dict(size=13, symbol="circle-open", color=INK, line=dict(width=2.5)),
            hoverinfo="skip", showlegend=False, name="search"))
        right_half = math.log10(r.damage) > (x0 + x1) / 2
        fig.add_annotation(x=math.log10(r.damage), y=r.ratioVsMedian, text=f"<b>{r.label}</b>", yshift=16,
                           xanchor="right" if right_half else "left", font=dict(color=INK, size=13), **label)
    fig.add_annotation(x=1, xref="paper", y=0, xanchor="left", xshift=6, text=_rtl(f"חציון {_pct(median)}"),
                       showarrow=False, font=dict(color=INK_2, size=12))
    for y, anchor, text in [(1, "top", "↑ חלק פדרלי גבוה מהחציון"), (0, "bottom", "↓ חלק פדרלי נמוך מהחציון")]:
        fig.add_annotation(x=0.01, y=y, xref="paper", yref="paper", xanchor="left", yanchor=anchor,
                           text=_rtl(text), font=dict(color=INK_2, size=12), **label)
    fig.update_layout(**base_layout(height=CHART_HEIGHT, margin=dict(l=10, r=80, t=10, b=10)),
                      hoverlabel_align="right")
    style_axes(fig)
    xt = list(range(6, math.floor(x1) + 1))
    yt = [v / 10 for v in range(math.ceil(y0 * 10), math.floor(y1 * 10) + 1)]
    fig.update_xaxes(type="log", range=[x0, x1], tickvals=[10 ** k for k in xt], ticktext=[_pow10(k) for k in xt],
                     automargin=True, title=dict(text=_rtl("נזק משוער במחוז (סקאלה לוגריתמית)"),
                                                 font=dict(color=INK_2, size=12)))
    fig.update_yaxes(range=[y0, y1], tickvals=yt, ticktext=[_pts(v) for v in yt], automargin=True,
                     title=dict(text=_rtl("יחס מימון פחות החציון (נקודות אחוז)"), font=dict(color=INK_2, size=12)))
    return fig


# ---------- tables ----------

def county_table(df):
    """Display copy of county rows: Hebrew headers, money in $M, ratios in percent (numbers stay sortable)."""
    return pd.DataFrame({
        "מחוז": df.countyName.to_numpy(), "מדינה": df.state.to_numpy(),
        "מימון פדרלי (מיליון $)": (df.federal / 1e6).round(2).to_numpy(),
        "נזק משוער (מיליון $)": (df.damage / 1e6).round(2).to_numpy(),
        "יחס מימון (%)": (df.fundingRatio * 100).round(1).to_numpy(),
        "הפרש מהחציון (נק׳ אחוז)": (df.ratioVsMedian * 100).round(1).to_numpy(),
        "הכרזות": df.nDeclarations.to_numpy(), "האסון העיקרי": _top_disaster(df),
    })


def state_table(ss):
    return pd.DataFrame({
        "מדינה": [_state_label(s) for s in ss.state],
        "מימון פדרלי (מיליון $)": (ss.federal / 1e6).round(1).to_numpy(),
        "נזק משוער (מיליון $)": (ss.damage / 1e6).round(1).to_numpy(),
        "Statewide מתוך הנזק (%)": (ss.statewideShare * 100).round(1).to_numpy(),
        "ללא מחוז מתוך הנזק (%)": (ss.damage_no_county / ss.damage.where(ss.damage > 0) * 100).round(1).to_numpy(),
    })


def top_disasters_table(top, county_damage):
    return pd.DataFrame({
        "הכרזה": [f"{t}-{n}" for t, n in zip(top.declarationType, top.disasterNumber)],
        "שם": top.declarationTitle, "שנה": top.year.astype(str),   # as a number st.dataframe shows "2,017"
        "סוג אסון": top.disasterGroup.map(GROUP_LABELS),
        "נזק משוער": [_money(v) for v in top.damage], "מימון פדרלי": [_money(v) for v in top.federal],
        "חלק פדרלי": [_pct(v) for v in top.federalShare],
        "חלק מנזק המחוז": [_pct(v / county_damage) if county_damage > 0 else "—" for v in top.damage],
    })


# ---------- brushing callbacks ----------

def selected_fips_from(selection):
    """FIPS codes (customdata[0]) of the points in a st.plotly_chart selection, unique, in order."""
    out = []
    for p in (selection or {}).get("points", []):
        c = p.get("customdata")
        out.append(c[0] if isinstance(c, (list, tuple)) else c)
    return list(dict.fromkeys(f for f in out if f))


def _on_scatter_select():
    st.session_state["selected_fips"] = selected_fips_from(st.session_state["county_scatter"]["selection"])


def _clear_selection():
    st.session_state["selected_fips"] = []


def _on_county_search(labels):
    """A searched county moves the map to its state (territories are off the map: back to the whole map)."""
    fips = st.session_state["county_search"]
    if fips:
        state = labels[fips][-2:]
        st.session_state["map_state"] = None if state in OFF_MAP else state


def _on_map_state(labels):
    """Focusing on another state clears a searched county outside it, so the card and the map show one place."""
    fips, state = st.session_state.get("county_search"), st.session_state["map_state"]
    if fips and state and labels[fips][-2:] != state:
        st.session_state["county_search"] = None


# The two selectboxes' keys are the single source of truth for the linked views: "map_state" (focused state) and
# "county_search" (focused county). A click on either chart writes them; both charts are then drawn from them.
# Each click also renews the charts' keys, so no stale Plotly selection is left dimming bars or counties.

def _next_click():
    st.session_state["geo_click"] = st.session_state.get("geo_click", 0) + 1


def _on_bar_click(key, labels):
    """A state bar -> focus on that state (a territory, off the map, or an emptied selection -> the whole map)."""
    points = st.session_state[key]["selection"].get("points", [])
    code = points[0]["customdata"][2] if points and points[0].get("customdata") else None
    st.session_state["map_state"] = None if code in OFF_MAP else code
    _on_map_state(labels)
    _next_click()


def _on_map_click(key, labels):
    """A county on the map -> it becomes the searched county, and its state the focused one."""
    fips = next((f for f in selected_fips_from(st.session_state[key]["selection"]) if f in labels), None)
    if fips:
        st.session_state["county_search"] = fips
        _on_county_search(labels)
    _next_click()


# ---------- section ----------

def _no_money_reason(f):
    if not f.decl_types or not f.groups:
        return "לא נבחרו סוגי הכרזה או סוגי אסון בסרגל הצד."
    if f.years[1] < MONEY_FROM:
        return f"נתוני המימון מתחילים ב-{MONEY_FROM}. הרחיבו את טווח השנים בסרגל הצד."
    if set(f.decl_types) == {"FM"}:
        return "להכרזות FM (סיוע בכיבוי שריפה) אין מימון PA. בחרו גם DR או EM."
    return "נסו להרחיב את טווח השנים או את סוגי האסון."


def _county_card(t, f, cs, fips, label, median):
    st.markdown(f"**כרטיס מחוז: {label}**")
    row = cs[cs.fips == fips]
    if row.empty:
        st.info("למחוז הזה אין הכרזות או מימון בסינון הנוכחי. נסו להרחיב את טווח השנים או את סוגי האסון.")
        return
    r = row.iloc[0]
    c = st.columns(4)[::-1]            # first tile on the right (RTL)
    c[0].metric("נזק משוער", _money(r.damage))
    c[1].metric("מימון פדרלי", _money(r.federal))
    if r.fundingRatio == r.fundingRatio:
        c[2].metric("יחס מימון", _pct(r.fundingRatio), f"{_pts(r.ratioVsMedian)} נק׳ מהחציון ({_pct(median)})",
                    delta_color="off", help="מימון פדרלי חלקי הנזק המשוער במחוז, לעומת החציון של המחוזות בסינון.")
    else:
        c[2].metric("יחס מימון", "לא מחושב", help=_md("נזק קטן מ-$1M או יחס מחוץ לטווח 25%–100%."))
    c[3].metric("הכרזות", int(r.nDeclarations))
    top = D.county_top_disasters(t, f, fips)
    if not top.empty:
        a = top.iloc[0]
        fed = f"החלק הפדרלי בו: {_pct(a.federalShare)}."
        share = f"הוא אחראי ל-{_pct(a.damage / r.damage)} מהנזק במחוז, ו{fed}" if r.damage > 0 else fed
        st.markdown(f"האסון שגרם לרוב הנזק במחוז: **{a.declarationTitle}** ({a.year}). {share}")
        st.dataframe(top_disasters_table(top, r.damage), hide_index=True, use_container_width=True)
        st.caption(f"האסונות עם הנזק הגבוה ביותר במחוז. השוו את החלק הפדרלי שלהם לחציון ({_pct(median)}) כדי "
                   "לזהות איזה אסון מסביר את החריגה.")
    if r.state in OFF_MAP:
        st.caption("המחוז נמצא מחוץ להטלה של המפה (פוארטו ריקו או טריטוריה), ולכן אינו מסומן בה.")
    elif r.fundingRatio != r.fundingRatio:
        st.caption("למחוז אין יחס מימון מחושב, ולכן הוא לא מופיע בגרף הפיזור.")


def render(t: dict, f: D.Filters) -> None:
    cs = D.county_stats(t, f)
    median = cs.attrs["median"]
    ss = D.state_stats(t, f)

    st.header("לאן הולך הכסף הפדרלי, ואילו מחוזות מקבלים יותר או פחות מהמקובל ביחס לנזק?", anchor="geography")
    st.markdown(finding("geography"))
    st.markdown(INTRO.format(years=_years(f)))
    if not (cs.federal > 0).any() and not (ss.federal > 0).any():
        st.info("אין נתוני מימון להצגה. " + _no_money_reason(f))
        return
    if f.years[1] >= FUNDING_INCOMPLETE_FROM:
        st.caption(f"⚠ הטווח כולל שנים מ-{FUNDING_INCOMPLETE_FROM} ואילך. המימון שלהן עדיין לא הושלם, ולכן הסכומים "
                   "והיחסים בהן נמוכים מהסופיים.")
    opts = D.county_options(t)
    labels = dict(zip(opts.fips, opts.label))

    st.subheader("מפת המחוזות ודירוג המדינות")
    st.markdown(EXPLAIN_MAP)
    c_search, c_state, c_measure = st.columns([2, 1.2, 1.8], gap="medium")   # RTL: the map controls sit above the map
    measure = c_measure.radio("צביעת המפה", [MEASURE_FEDERAL, MEASURE_RATIO], horizontal=True, key="map_measure")
    searched = c_search.selectbox("איתור מחוז", opts.fips.tolist(), index=None, key="county_search",
                                  format_func=lambda x: labels.get(x, x), placeholder="חיפוש מחוז לפי שם...",
                                  on_change=_on_county_search, args=(labels,))
    state = c_state.selectbox("מיקוד במדינה", [s for s in STATE_NAMES if s not in OFF_MAP], index=None, key="map_state",
                              format_func=_state_label, placeholder="כל ארה״ב",
                              on_change=_on_map_state, args=(labels,))
    selected = cs.fips[cs.fips.isin(st.session_state.get("selected_fips") or [])].tolist()
    click = st.session_state.get("geo_click", 0)
    map_key, bars_key = f"county_map_{click}", f"state_bars_{click}"

    bar_col, map_col = st.columns([2, 3], gap="medium")      # RTL: the map, the main view, on the right
    with map_col:
        ratio = measure == MEASURE_RATIO
        st.markdown(f"**יחס המימון במחוז לעומת החציון ({_pct(median)})**" if ratio else "**מימון פדרלי לפי מחוז**")
        if (cs.ratioVsMedian.notna() if ratio else cs.federal > 0).any():
            st.plotly_chart(_cached_map(f, measure, tuple(selected), searched, state, cs, median, labels),
                            use_container_width=True, theme=None, config={"scrollZoom": True}, key=map_key,
                            on_select=partial(_on_map_click, map_key, labels), selection_mode="points")
            st.caption("**לחיצה על מחוז** פותחת את הכרטיס שלו, ממקדת את המפה במדינה שלו ומדגישה אותה בעמודות. "
                       "**להתקרבות:** גלגלת העכבר, או בחירת מדינה בתיבה או בעמודות. גרירה מזיזה את המפה, "
                       "ולחיצה כפולה מחזירה לתצוגה ההתחלתית.")
        else:
            st.info(_md("אין מחוזות עם יחס מימון מחושב בסינון הנוכחי (נדרש נזק של $1M לפחות).") if ratio
                    else "אין מימון ברמת מחוז בסינון הנוכחי.")
        if ratio:
            st.caption(_md(f"יחס מימון = מימון פדרלי חלקי הנזק המשוער במחוז. כחול: חלק פדרלי גבוה מהחציון "
                           f"({_pct(median)}), אדום: נמוך ממנו, כמעט לבן: קרוב לחציון. אפור בהיר עם קווי מתאר אפורים: "
                           "היחס לא חושב, כי הנזק קטן מ-$1M או שהיחס מחוץ לטווח 25%–100%."))
        else:
            st.caption("כל מחוז צבוע לפי סכום המימון הפדרלי שקיבל. הסקאלה לוגריתמית: כל סימון בסרגל הצבע גדול פי 10 "
                       "מקודמו. אפור בהיר: אין מימון ברמת מחוז.")
        total = ss.damage.sum()
        sw, nc = (ss.damage_statewide.sum() / total, ss.damage_no_county.sum() / total) if total > 0 else (0, 0)
        st.caption(f"{sw:.0%} מהנזק בסינון רשום ברמת Statewide (כל המדינה) ו-{nc:.0%} בלי מחוז: הכסף הזה נספר "
                   "בעמודות המדינות, אבל לא במפת המחוזות. פוארטו ריקו והטריטוריות לא מופיעות בהטלה של המפה, אבל "
                   "נמצאות בעמודות ובחיפוש.")
        with st.expander("הצגה כטבלה"):
            st.dataframe(county_table(cs.sort_values("federal", ascending=False)), hide_index=True,
                         use_container_width=True)
    with bar_col:
        st.markdown("**מימון פדרלי לפי מדינה, כולל Statewide**")
        st.plotly_chart(state_bars_figure(ss, focus=state), use_container_width=True, theme=None, key=bars_key,
                        on_select=partial(_on_bar_click, bars_key, labels), selection_mode="points")
        st.caption(f"עד {TOP_STATES} המדינות והטריטוריות עם המימון הגבוה ביותר. לחיצה על עמודה ממקדת בה את המפה; "
                   "מדינה ממוקדת שאינה ברשימה נוספת כשורה בתחתית, עם המקום שלה בדירוג (#). צבע העמודה כהה יותר ככל שהמימון גדול יותר, בסקאלה של המפה. הסכום כולל פרויקטים ברמת Statewide "
                   "ופרויקטים בלי מחוז, ולכן הוא גבוה מסכום המחוזות של המדינה במפה. ריחוף מציג את הנזק ואת חלק "
                   "ה-Statewide.")
        with st.expander("הצגה כטבלה"):
            st.dataframe(state_table(ss[ss.federal != 0]), hide_index=True, use_container_width=True)
    if searched:   # one search box (above the map); its card sits right under the map row
        _county_card(t, f, cs, searched, labels.get(searched, searched), median)

    st.subheader("נזק מול יחס מימון: אילו מחוזות חורגים מהחציון?")
    st.markdown(EXPLAIN_SCATTER.format(median=_pct(median)))
    n_ratio = int(cs.ratioVsMedian.notna().sum())
    st.caption(_md(f"מוצגים {n_ratio:,} מתוך {len(cs):,} המחוזות בסינון: רק מחוזות עם נזק של $1M לפחות ויחס מימון "
                   "בין 25% ל-100%. החציון מחושב מחדש לכל סינון."))
    if n_ratio:
        st.plotly_chart(scatter_figure(cs, median, selected, searched), use_container_width=True, theme=None,
                        key="county_scatter", on_select=_on_scatter_select, selection_mode=("box", "lasso"))
    else:
        st.info(_md("אין מחוזות עם יחס מימון מחושב בסינון הנוכחי (נדרש נזק של $1M לפחות)."))

    sel = cs[cs.fips.isin(selected)].sort_values("federal", ascending=False)
    if sel.empty:
        st.caption("עדיין לא סומנו מחוזות.")
    else:
        pooled = sel.federal.sum() / sel.damage.sum() if sel.damage.sum() > 0 else float("nan")
        count = f"סומנו {len(sel)} מחוזות" if len(sel) > 1 else "סומן מחוז אחד"
        st.markdown(_md(f"**{count}** · נזק משוער {_money(sel.damage.sum())} · מימון פדרלי "
                        f"{_money(sel.federal.sum())} · יחס מימון משוקלל {_pct(pooled)}"))
        st.dataframe(county_table(sel), hide_index=True, use_container_width=True)
    st.button("ניקוי בחירה", on_click=_clear_selection, disabled=sel.empty, key="geo_clear_selection")
    with st.expander("הצגה כטבלה"):
        pts = cs.dropna(subset=["ratioVsMedian"])
        st.dataframe(county_table(pts.iloc[pts.ratioVsMedian.abs().argsort()[::-1]]), hide_index=True,
                     use_container_width=True)
