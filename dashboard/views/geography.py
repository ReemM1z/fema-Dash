"""View 4 (T6, T7): where federal PA money goes, by state, by county and by party.

1. A state choropleth with a measure switch (federal money, or federal share of damage against the median state)
   beside ranked state bars. A click on either focuses the map on that state.
2. Counties: estimated damage against the federal share, so counties with the same damage can be compared.
3. Party: money and federal share by the state's party and the president's party.
Figure builders are pure.
"""
import math
from functools import partial

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import data as D
from dashboard.config import (CONTEXT_COLOR, DIVERGING_RED_BLUE, FUNDING_INCOMPLETE_FROM, INK, INK_2, MIN_DAMAGE_FOR_RATIO,
                              MONEY_FROM, CPI_BASE_YEAR, NO_DATA, PARTY_COLORS, PRESIDENT_LABELS, SEQUENTIAL_BLUE,
                              SERIES_COLOR, STATE_PARTY_LABELS, SURFACE, base_layout, fmt_money, style_axes)

MEASURE_FEDERAL, MEASURE_RATIO = "מימון פדרלי ($)", "החלק הפדרלי מול החציון"
RATIO_LIMIT = 0.2        # symmetric colour domain around the median state (+-20 points)
TOP_STATES = 15
ABOVE_MEDIAN = 8          # of the TOP_STATES bars in the ratio view: the highest 8, and the lowest 7
CHART_HEIGHT = 440
SIMILAR_DAMAGE = 1.5      # counties "with similar damage": from 1/1.5 to 1.5 times the county's damage
MIN_SIMILAR = 10          # fewer counties than this are not a comparison (the few with billions in damage)
# WebGL (tile map) traces: SVG geo traces re-project all ~3,200 polygons on every wheel or drag step (~0.4 s).
# Plotly 7 dropped the *mapbox names; older Streamlit front ends only know those.
MAP = "mapbox" if hasattr(go, "Choroplethmapbox") else "map"
ChoroplethGL, LineGL = getattr(go, f"Choropleth{MAP}"), getattr(go, f"Scatter{MAP}")
US_SIZE, US_ZOOM, MAX_SCALE = (53, 32), 2.85, 20  # whole map in map degrees (width, height); zoom limit for DC
# shortcut: US_ZOOM is fixed (tile maps do not fit their container), set for a ~490 px column (1366 px screen)
US_VIEW = dict(center=dict(lon=0, lat=-0.5), zoom=US_ZOOM)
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


HOVER = "<b>%{customdata[1]}</b><br>" + "<br>".join(f"\u202b{s}\u202c" for s in [
    "מימון פדרלי: %{customdata[2]}", "נזק מוערך: %{customdata[3]}", "החלק הפדרלי: %{customdata[4]}",
    "חלק מכל המימון: %{customdata[5]}"]) + "<extra></extra>"

INTRO = ("**מעט מדינות מקבלות את רוב הכסף.** פוארטו ריקו, לואיזיאנה וניו יורק קיבלו יחד חצי מהמימון הפדרלי מאז 1999.")
EXPLAIN_MAP = "**צבע כהה יותר הוא יותר כסף.** לחיצה על מדינה במפה או על עמודה ממקדת את המפה בה."
EXPLAIN_OFF_MAP = "**פוארטו ריקו ואיי הבתולה לא מופיעות במפה,** אבל הן נמצאות בדירוג שלצדה."
EXPLAIN_RATIO = ("**אפשר להציג גם את החלק הפדרלי מהנזק המוערך:** כחול מעל המדינה החציונית, אדום מתחתיה. הבחירה משנה גם את "
                 "המפה וגם את הדירוג.")

# Fixed text for the default selection; tests/test_findings.py recomputes every number in it.
FIXED = "(1999–2023, בלי קורונה, בלי קשר למסננים)"
COUNTY_FINDING = (
    f"**כן. באותו נזק מוערך, מחוזות שונים מקבלים חלק פדרלי שונה** {FIXED}. במחוזות עם נזק מוערך של \\$30M–\\$100M, "
    "החלק הפדרלי נע לרוב בין 59% ל-86%. ככל שהאסון מאוחר יותר החלק גבוה יותר: 73% באסונות של 1999–2007, "
    "83% באסונות של 2017–2023.")
COUNTY_MONEY = ("**גם בין המחוזות הכסף מרוכז:** 35 מחוזות קיבלו חצי מהמימון שמשויך למחוז. רק 48% מהמימון משויך למחוז. "
                "השאר רשום ברמת המדינה או בלי מחוז, ולכן אינו מופיע בגרף.")
EXPLAIN_COUNTIES = ("**כל נקודה היא מחוז.** ימינה יותר: יותר נזק מוערך. גבוה יותר: הממשל הפדרלי מימן חלק גדול יותר ממנו. "
                    "לחיצה על נקודה, או חיפוש, מסמנת מחוז ומשווה אותו למחוזות עם נזק דומה.")
PARTY_FINDING = (
    f"**בדולרים נראה שכן, אבל ביחס לנזק המוערך ההבדל כמעט נעלם** {FIXED}.\n"
    "- **בדולרים:** מדינות דמוקרטיות קיבלו \\$2.7B בשנה תחת נשיא דמוקרטי ו-\\$1.9B תחת רפובליקני. מדינות רפובליקניות "
    "קיבלו \\$4.5B תחת נשיא רפובליקני ו-\\$1.4B תחת דמוקרטי.\n"
    "- **למה זה מטעה:** אסונות בודדים קובעים את הסכום. 2012, שנת סנדי, בניו יורק ובניו ג׳רזי היא 69% מהכסף של המדינות "
    "הדמוקרטיות תחת נשיא דמוקרטי. 2005, שנת קתרינה, בלואיזיאנה ובמיסיסיפי היא 53% מהכסף של הרפובליקניות תחת נשיא רפובליקני.\n"
    "- **ביחס לנזק המוערך:** החלק הפדרלי תחת נשיא דמוקרטי ותחת רפובליקני כמעט זהה, 82% מול 81% במדינות הדמוקרטיות ו-75% מול 74% ברפובליקניות. "
    "רק 19 מ-36 המדינות קיבלו חלק גבוה יותר תחת נשיא ממפלגתן, כמעט כמו הטלת מטבע.")
PARTY_LIMITS = "**מגבלה.** הנתונים מכסים חמישה נשיאים בלבד, ולכן אי אפשר לשלול השפעה קטנה."


# ---------- formatting ----------

def _money(x):
    return "—" if x != x else "$0" if x == 0 else fmt_money(x)


def _pts(d):
    """A ratio difference as signed percentage points: 0.134 -> '+13'."""
    v = round(d * 100)
    return "0" if v == 0 else f"{v:+d}"


def _pct(x):
    return "—" if x != x else f"{x:.0%}"


def _pow10(k):
    """Tick label for 10**k dollars, 3 <= k <= 11: 6 -> '$1M', 10 -> '$10B'."""
    return f"${10 ** (k % 3)}{'KMB'[k // 3 - 1]}"


def _state_label(code):
    return f"{STATE_NAMES.get(code, code)} ({code})"


def with_ratio(ss):
    """state_stats plus the federal share of damage and its distance from the median state; returns (ss, median)."""
    ratio = ss.federal / ss.damage.where(ss.damage >= MIN_DAMAGE_FOR_RATIO)
    return ss.assign(ratio=ratio, ratioVsMedian=ratio - ratio.median()), ratio.median()


# ---------- figure builders (pure) ----------

def _subset(by_id, ids):
    return {"type": "FeatureCollection", "features": [by_id[i] for i in ids]}


def _bbox(features):
    """Bounding box of county polygons: (lon, lat) minimum and maximum."""
    pts = np.concatenate([r for ft in features for r in D.county_rings(ft)])
    return pts.min(0), pts.max(0)


def focus_state(fig, geojson, states, state):
    """Zooms the map to one state. The zoom lives in the figure because Streamlit rebuilds a changed chart, which
    drops whatever the reader zoomed with the wheel. states = {county fips: state code}."""
    lo, hi = _bbox([ft for ft in geojson["features"] if states.get(ft["id"]) == state])
    lon, lat = (lo + hi) / 2
    scale = 0.8 * min(US_SIZE[0] / (hi[0] - lo[0]), US_SIZE[1] / (hi[1] - lo[1]))
    zoom = US_ZOOM + math.log2(min(max(scale, 1), MAX_SCALE))
    return fig.update_layout({MAP: dict(center=dict(lon=lon, lat=lat), zoom=zoom)})


def _fade(scale):
    """A colorscale blended toward white. Opacity would show the county seams inside a faded state."""
    return [[p, "#" + "".join(f"{round(255 - 0.3 * (255 - int(c[i:i + 2], 16))):02x}" for i in (1, 3, 5))]
            for p, c in scale]


def map_figure(ss, geojson, measure, states, focus=None):
    """State choropleth. The only geometry is counties, so each county is painted with its state's value and no
    county borders: it reads as one state shape, with the state borders on top. With focus, the other states fade."""
    ss, median = with_ratio(ss)
    by_id = {ft["id"]: ft for ft in geojson["features"]}
    m = pd.DataFrame({"fips": list(by_id)})
    m["state"] = m.fips.map(states)
    m = m.merge(ss, on="state", how="left")
    total = ss.federal.sum()
    custom = np.column_stack([m.state.fillna(""), [_state_label(c) for c in m.state.fillna("")],
                              [_money(v) for v in m.federal], [_money(v) for v in m.damage],
                              [_pct(v) for v in m.ratio], [_pct(v / total) if total > 0 else "—" for v in m.federal]])
    if measure == MEASURE_RATIO:
        has, z = m.ratioVsMedian.notna(), m.ratioVsMedian
        ticks = [-RATIO_LIMIT, -RATIO_LIMIT / 2, 0, RATIO_LIMIT / 2, RATIO_LIMIT]
        text = [_pts(v) for v in ticks]
        scale = dict(colorscale=DIVERGING_RED_BLUE, zmin=-RATIO_LIMIT, zmax=RATIO_LIMIT, zmid=0)
        title = f"נקודות אחוז מהחציון ({_pct(median)})"
    else:
        has = m.federal > 0
        z = np.log10(m.federal.where(has))
        lo = math.floor(z.min()) if has.any() else 6
        hi = max(z.max() if has.any() else 0, lo + 1)
        ticks = list(range(lo, math.floor(hi) + 1))
        text = [_pow10(k) for k in ticks]
        scale = dict(colorscale=SEQUENTIAL_BLUE, zmin=lo, zmax=hi)
        title = "מימון פדרלי (סקאלה לוגריתמית)"
    border = dict(width=0)
    fig = go.Figure()
    focused = m.state == focus if focus else pd.Series(True, index=m.index)
    for name, mask in (("no-data", ~has & focused), ("data", has & focused),
                       ("faded-no-data", ~has & ~focused), ("faded-data", has & ~focused)):
        d = m[mask]
        if d.empty:
            continue
        if name.endswith("no-data"):
            style = dict(z=np.zeros(len(d)), zmin=0, zmax=1, colorscale=[[0, NO_DATA], [1, NO_DATA]], showscale=False)
        else:
            style = dict(z=z[mask], **scale, showscale=name == "data", colorbar=dict(
                tickvals=ticks, ticktext=text, thickness=12, len=0.8, outlinewidth=0, orientation="h", y=0,
                yanchor="top", title=dict(text=_rtl(title), side="top"), tickfont=dict(color=INK_2, size=14),
                title_font=dict(color=INK_2, size=14)))
            if name == "faded-data":
                style["colorscale"] = _fade(scale["colorscale"])
        fig.add_trace(ChoroplethGL(geojson=_subset(by_id, d.fips), featureidkey="id", locations=d.fips,
                                   marker_line=border, customdata=custom[mask.to_numpy()], hovertemplate=HOVER,
                                   name=name, **style,
                                   # a click selects one county: without this Plotly dims all the others until the
                                   # rerun, which flashes every county border
                                   selected_marker_opacity=1, unselected_marker_opacity=1))
    lon, lat = D.state_borders(geojson)
    fig.add_trace(LineGL(lon=lon, lat=lat, mode="lines", line=dict(color=SURFACE, width=1), hoverinfo="skip",
                         showlegend=False, name="states"))
    fig.update_layout(**base_layout(height=CHART_HEIGHT, margin=dict(l=0, r=0, t=0, b=95)), hoverlabel_align="right")   # b: room for the colorbar labels
    # white-bg: no tiles, no network; the bounds keep the reader from losing the map
    return fig.update_layout({MAP: dict(style="white-bg", bounds=dict(west=-60, east=60, south=-40, north=40),
                                        **US_VIEW)})


@st.cache_data(show_spinner=False, max_entries=16)
def _cached_base_map(f, measure, focus, _ss, _states):
    """The map per (filters, measure, focus). _ss/_states follow from f, so they are not hashed."""
    return map_figure(_ss, D.load_counties_geojson(), measure, _states, focus)


def _blues(values):
    """Light to dark blue by value, on the map's scale and, like the map, logarithmic (states span ~30x)."""
    from plotly.colors import sample_colorscale
    v = np.log10(np.asarray(values, dtype=float))
    span = v.max() - v.min() if len(v) else 0
    return sample_colorscale(SEQUENTIAL_BLUE, list(0.15 + 0.85 * (v - v.min()) / span) if span else [1.0] * len(v))


def ratio_bars_figure(ss, n=TOP_STATES, focus=None):
    """The bars of the ratio view: the states with the highest and the lowest federal share, as the distance from the median
    state, in the map's colours. States without a valid share (little damage) are left out. A focused state is outlined,
    and added in its place when it is not among the n. customdata[2] is the state code, as in state_bars_figure."""
    ss, median = with_ratio(ss)
    ranked = ss.dropna(subset=["ratio"]).sort_values("ratio", ascending=False, ignore_index=True)
    ranked["rank"] = ranked.index + 1
    ends = pd.concat([ranked.head(ABOVE_MEDIAN), ranked.tail(n - ABOVE_MEDIAN)]) if len(ranked) > n else ranked
    top = ranked[ranked["rank"].isin(ends["rank"]) | (ranked.state == focus)].iloc[::-1]    # largest on top
    focused = (top.state == focus).to_numpy()
    any_focus = focused.any()
    from plotly.colors import sample_colorscale
    at = ((top.ratioVsMedian.clip(-RATIO_LIMIT, RATIO_LIMIT) + RATIO_LIMIT) / (2 * RATIO_LIMIT)).tolist()
    fig = go.Figure(go.Bar(
        x=top.ratioVsMedian * 100, y=[_state_label(s) for s in top.state], orientation="h",
        text=[_pts(v) for v in top.ratioVsMedian], textposition="outside", cliponaxis=False, constraintext="none",
        textfont=dict(color=INK, size=14),
        marker=dict(color=sample_colorscale(DIVERGING_RED_BLUE, at) if at else [], cornerradius=4,
                    opacity=np.where(focused | (not any_focus), 1, 0.3), line=dict(color=INK, width=np.where(focused, 2, 0))),
        selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=1)),
        customdata=np.column_stack([[_money(v) for v in top.damage], [_pct(v) for v in top.ratio], top.state,
                                    [_money(v) for v in top.federal], top["rank"].astype(str)]),
        hovertemplate="<b>%{y}</b><br>" + "<br>".join(_rtl(s) for s in [
            "החלק הפדרלי: %{customdata[1]}", f"המדינה החציונית: {_pct(median)}", "מימון פדרלי: %{customdata[3]}",
            "נזק מוערך: %{customdata[0]}", f"מקום %{{customdata[4]}} מתוך {len(ranked)}"]) + "<extra></extra>"))
    fig.add_vline(x=0, line=dict(color=INK_2, width=1.5))
    fig.update_layout(**base_layout(height=CHART_HEIGHT, margin=dict(l=10, r=10, t=10, b=45), bargap=0.4,
                                    showlegend=False), hoverlabel_align="right")
    style_axes(fig)
    reach = max(top.ratioVsMedian.abs().max() * 100 if len(top) else 0, 1) * 1.45    # symmetric: the median in the middle
    fig.update_xaxes(showticklabels=False, showgrid=False, range=[-reach * 1.15, reach * 1.15])   # room for the labels in a narrow column
    # the axis title as a note on the right edge: centred under these short bars it would run off the chart
    fig.add_annotation(text=_rtl(f"נקודות אחוז מהחציון ({_pct(median)})"), x=1, xref="paper", xanchor="right", y=0,
                       yref="paper", yanchor="top", yshift=-10, showarrow=False, font=dict(size=15, color=INK))
    fig.update_yaxes(showgrid=False, ticks="", tickfont=dict(color=INK, size=14), title_text="מדינה או טריטוריה")
    return fig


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
        textposition="outside", cliponaxis=False, constraintext="none", textfont=dict(color=INK, size=14),
        marker=dict(color=_blues(top.federal), cornerradius=4, opacity=np.where(focused | (focus is None), 1, 0.3),
                    line=dict(color=INK, width=np.where(focused, 2, 0))),
        selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=1)),  # the focus does the emphasis
        customdata=np.column_stack([[_money(v) for v in top.damage], [_pct(v) for v in top.statewideShare],
                                    top.state]),
        hovertemplate="<b>%{y}</b><br>" + "<br>".join(_rtl(s) for s in [
            "מימון פדרלי: %{text}", "נזק מוערך: %{customdata[0]}",
            "חלק ה-Statewide מהנזק המוערך: %{customdata[1]}"]) + "<extra></extra>"))
    fig.update_layout(**base_layout(height=CHART_HEIGHT, margin=dict(l=10, r=10, t=10, b=45), bargap=0.55,
                                    showlegend=False), hoverlabel_align="right")
    style_axes(fig)
    fig.update_xaxes(showticklabels=False, showgrid=False, title_text=_rtl("מימון פדרלי (דולרים)"),
                     range=[0, (top.federal.max() if len(top) else 1) * 1.6])   # room for the labels, also in a narrow column
    fig.update_yaxes(showgrid=False, ticks="", tickfont=dict(color=INK, size=14), title_text="מדינה או טריטוריה")
    return fig


def county_figure(cs, state=None, county=None):
    """One dot per county with a valid federal share: damage (log) against the share, and the median county as a line.
    With a focused state its counties keep the colour and the rest turn gray. The chosen county gets a ring and its name.
    customdata[0] is the FIPS, which the click callback reads."""
    d = cs.dropna(subset=["fundingRatio"])
    label = d.countyName + ", " + d.state
    focused = d.state == state if state else pd.Series(True, index=d.index)
    hover = "<b>%{customdata[1]}</b><br>" + "<br>".join(_rtl(s) for s in [
        "החלק הפדרלי: %{customdata[2]}", "נזק מוערך: %{customdata[3]}", "מימון פדרלי: %{customdata[4]}"]) + "<extra></extra>"
    fig = go.Figure()

    def dots(mask, name, **marker):
        p = d[mask]
        if len(p):
            fig.add_trace(go.Scattergl(
                x=p.damage, y=p.fundingRatio, mode="markers", name=name, marker=marker, hovertemplate=hover,
                customdata=np.column_stack([p.fips, label[mask], [_pct(v) for v in p.fundingRatio],
                                            [_money(v) for v in p.damage], [_money(v) for v in p.federal]]),
                selected=dict(marker=dict(opacity=marker["opacity"])), unselected=dict(marker=dict(opacity=marker["opacity"]))))
    dots(~focused, "rest", color=CONTEXT_COLOR, size=6, opacity=0.35)
    dots(focused, "counties", color=SERIES_COLOR, size=8 if state else 6, opacity=0.8 if state else 0.45)
    dots(d.fips == county, "chosen", color=SERIES_COLOR, size=14, opacity=1, line=dict(color=INK, width=2.5))
    median = d.fundingRatio.median()
    if len(d):
        fig.add_hline(y=median, line=dict(color=INK, width=1.5, dash="dash"))
        fig.add_annotation(x=1, xref="paper", xanchor="right", y=median, yanchor="bottom", showarrow=False,
                           text=_rtl(f"המחוז החציוני: {_pct(median)}"), bgcolor="rgba(255,255,255,0.8)", font=dict(size=14, color=INK))
    for r in d[d.fips == county].itertuples():
        fig.add_annotation(x=math.log10(r.damage), y=r.fundingRatio, text=f"<b>{r.countyName}, {r.state}</b>", showarrow=False,
                           yshift=20, bgcolor="rgba(255,255,255,0.85)", font=dict(size=14, color=INK))
    fig.update_layout(**base_layout(height=CHART_HEIGHT, margin=dict(l=10, r=10, t=10, b=50), showlegend=False),
                      hoverlabel_align="right")
    style_axes(fig)
    ticks = range(6, 12)
    fig.update_xaxes(type="log", tickvals=[10 ** k for k in ticks], ticktext=[_pow10(k) for k in ticks],
                     title_text=_rtl("נזק מוערך (דולרים, סקאלה לוגריתמית)"))
    fig.update_yaxes(tickformat=".0%", range=[0.22, 1.04], title_text=_rtl("החלק הפדרלי מהנזק המוערך"))
    return fig


def county_note(cs, county, label):
    """The chosen county in words, against the counties with similar damage."""
    d = cs.dropna(subset=["fundingRatio"]).set_index("fips")
    if county not in d.index:
        return (f"**{label}:** אין לו חלק פדרלי להצגה בבחירה הזו. החלק מחושב רק לנזק מוערך של {_money(MIN_DAMAGE_FOR_RATIO)} ומעלה, "
                "ורק כשהוא בין 25% ל-100%.").replace("$", "\\$")
    c = d.loc[county]
    near = d[d.damage.between(c.damage / SIMILAR_DAMAGE, c.damage * SIMILAR_DAMAGE)].drop(county).fundingRatio
    text = f"**{label}:** החלק הפדרלי הוא {_pct(c.fundingRatio)} מנזק מוערך של {_money(c.damage)}."
    if len(near) < MIN_SIMILAR:
        text += " אין מספיק מחוזות עם נזק מוערך דומה כדי להשוות."
    else:
        text += (f" ב-{len(near):,} המחוזות עם נזק מוערך דומה החציון הוא {_pct(near.median())}, "
                 f"ו-{_pct((near < c.fundingRatio).mean())} מהם קיבלו חלק נמוך יותר.")
    return text.replace("$", "\\$")


def party_figure(pm, column, title, fmt, top=None):
    """Grouped bars: the state's party on the x axis, one colour per president's party. column of D.party_money."""
    fig = go.Figure()
    for p, d in pm.groupby("president"):
        fig.add_trace(go.Bar(
            x=[_rtl(STATE_PARTY_LABELS[s]) for s in d.stateParty], y=d[column], name=_rtl(PRESIDENT_LABELS[p]),
            marker=dict(color=PARTY_COLORS[p], cornerradius=4), text=[fmt(v) for v in d[column]], textposition="outside",
            cliponaxis=False, constraintext="none", textfont=dict(color=INK, size=14),
            customdata=np.column_stack([[_money(v) for v in d.federal], [_money(v) for v in d.damage],
                                        [_pct(v) for v in d.federalShare], d.nYears.astype(str)]),
            hovertemplate="<b>%{x}</b><br>" + "<br>".join(_rtl(s) for s in [
                PRESIDENT_LABELS[p] + " (%{customdata[3]} שנים)", "מימון פדרלי בסך הכול: %{customdata[0]}",
                "נזק מוערך: %{customdata[1]}", "החלק הפדרלי: %{customdata[2]}"]) + "<extra></extra>"))
    fig.update_layout(**base_layout(height=360, barmode="group", bargap=0.3, margin=dict(l=10, r=10, t=80, b=50),
                                    title=dict(text=_rtl(title), x=1, xanchor="right", font=dict(size=16)),
                                    legend=dict(orientation="h", yanchor="bottom", y=1.02, x=1, xanchor="right")),
                      hoverlabel_align="right")
    style_axes(fig)
    fig.update_xaxes(showgrid=False, tickfont=dict(color=INK, size=14), title_text=_rtl("המדינה, לפי הצבעתה לנשיאות"))
    fig.update_yaxes(visible=False, range=[0, top or (pm[column].max() or 1) * 1.15])
    return fig


# ---------- focus callbacks ----------

# "map_state" (the focused state) is the single source of truth: the selectbox and a click on either chart write it.
# Each click also renews the charts' keys, so no stale Plotly selection is left dimming bars or states.

def _focus_from_click(key, index):
    """customdata[index] of the clicked point is the state code; territories are off the map (-> whole map)."""
    points = st.session_state[key]["selection"].get("points", [])
    code = points[0]["customdata"][index] if points and points[0].get("customdata") else None
    st.session_state["map_state"] = code if code in STATE_NAMES and code not in OFF_MAP else None
    st.session_state["geo_click"] = st.session_state.get("geo_click", 0) + 1


# Plotly's reset button only redraws in the browser and Streamlit does not report it, so this small component listens for
# a click on it, in the map and in the county chart, and tells Python. data = whether a state is focused at all.
RESET_JS = """
export default function ({ data, setTriggerValue }) {
  const onClick = (e) => {
    const button = e.target.closest?.(".modebar-btn");
    const reset = button && (button.dataset.attr === "reset" || (button.dataset.attr === "zoom" && button.dataset.val === "reset"));
    if (data && reset && button.closest('[class*="st-key-county_scatter"], [class*="st-key-state_map"]')) setTriggerValue("reset", true);
  };
  document.addEventListener("click", onClick, true);
  return () => document.removeEventListener("click", onClick, true);
}
"""


def _clear_focus():
    """The reset button of the map or of the county chart: back to the whole country."""
    st.session_state["map_state"] = None


def _county_from_click(key):
    points = st.session_state[key]["selection"].get("points", [])
    if points and points[0].get("customdata"):
        st.session_state["county_pick"] = points[0]["customdata"][0]
    st.session_state["county_click"] = st.session_state.get("county_click", 0) + 1


# ---------- section ----------

def _no_money_reason(f):
    if not f.decl_types or not f.groups:
        return "לא נבחרו סוגי הכרזה או סוגי אסון בסרגל הצד."
    if f.years[1] < MONEY_FROM:
        return f"נתוני המימון מתחילים ב-{MONEY_FROM}. הרחיבו את טווח השנים בסרגל הצד."
    if set(f.decl_types) == {"FM"}:
        return "להכרזות FM (סיוע בכיבוי שריפה) אין מימון PA. בחרו גם DR או EM."
    return "נסו להרחיב את טווח השנים או את סוגי האסון."


def render(t: dict, f: D.Filters) -> None:
    ss = D.state_stats(t, f)
    st.markdown(INTRO)
    st.markdown(f"נתוני הכסף: 1999–2023, בלי קורונה, מותאמים לאינפלציה (מחירי {CPI_BASE_YEAR}).")
    if not (ss.federal > 0).any():
        st.info("אין נתוני מימון להצגה. " + _no_money_reason(f))
        return
    if f.years[1] >= FUNDING_INCOMPLETE_FROM:
        st.caption(f"⚠ הטווח כולל שנים מ-{FUNDING_INCOMPLETE_FROM} ואילך. המימון שלהן עדיין לא הושלם, ולכן הסכומים "
                   "והיחסים בהן נמוכים מהסופיים.")
    opts = D.county_options(t)
    states = dict(zip(opts.fips, opts.label.str[-2:]))

    st.subheader("המימון הפדרלי לפי מדינה")
    for line in (EXPLAIN_MAP, EXPLAIN_OFF_MAP, EXPLAIN_RATIO):
        st.markdown(line)
    c_state, c_measure = st.columns([2, 3], gap="medium")
    measure = c_measure.radio("מה להציג", [MEASURE_FEDERAL, MEASURE_RATIO], horizontal=True, key="map_measure")
    state = c_state.selectbox("מיקוד במדינה", [s for s in STATE_NAMES if s not in OFF_MAP], index=None, key="map_state",
                              format_func=_state_label, placeholder="כל ארה״ב")
    click = st.session_state.get("geo_click", 0)
    map_key, bars_key = f"state_map_{click}", f"state_bars_{click}"

    bar_col, map_col = st.columns([2, 3], gap="medium")      # RTL: the map, the main view, on the right
    with map_col:
        geojson = D.load_counties_geojson()
        fig = _cached_base_map(f, measure, state, ss, states)   # st.cache_data returns a fresh copy
        if state:
            fig = focus_state(fig, geojson, states, state)
        st.plotly_chart(fig, use_container_width=True, theme=None, config={"scrollZoom": True}, key=map_key,
                        on_select=partial(_focus_from_click, map_key, 0), selection_mode="points")
    with bar_col:
        ratio = measure == MEASURE_RATIO                         # the bars show the measure that colours the map
        st.plotly_chart((ratio_bars_figure if ratio else state_bars_figure)(ss, focus=state), use_container_width=True, theme=None, key=bars_key,
                        on_select=partial(_focus_from_click, bars_key, 2), selection_mode="points")
        st.caption(f"{ABOVE_MEDIAN} המדינות והטריטוריות עם החלק הפדרלי הגבוה ביותר, ו-{TOP_STATES - ABOVE_MEDIAN} עם הנמוך ביותר."
                   if ratio else f"{TOP_STATES} המדינות עם המימון הגבוה ביותר.")

    render_counties(t, f, opts, state)
    render_party(t, f)
    st.components.v2.component("chart_reset", js=RESET_JS)(key="chart_reset", data=bool(state), on_reset_change=_clear_focus)


def render_counties(t, f, opts, state):
    st.subheader("האם יש מחוזות שמקבלים יותר על אותו נזק מוערך?")
    for line in (COUNTY_FINDING, COUNTY_MONEY, EXPLAIN_COUNTIES):
        st.markdown(line)
    cs, labels = D.county_stats(t, f), dict(zip(opts.fips, opts.label))
    county = st.selectbox("חיפוש מחוז", list(labels), index=None, key="county_pick", format_func=labels.get, placeholder="כל המחוזות")
    if county:
        st.markdown(county_note(cs, county, labels[county]))
    if cs.fundingRatio.isna().all():
        st.info("אין בבחירה הזו מחוזות עם מספיק נזק מוערך כדי לחשב חלק פדרלי.")
        return
    key = f"county_scatter_{st.session_state.get('county_click', 0)}"
    st.plotly_chart(county_figure(cs, state, county), use_container_width=True, theme=None, key=key,
                    on_select=partial(_county_from_click, key), selection_mode="points")
    st.caption(f"{cs.fundingRatio.notna().sum():,} מחוזות עם נזק מוערך של מיליון דולר ומעלה."
               + (f" בכחול: המחוזות של {_state_label(state)}, המדינה שבמיקוד." if state else ""))


def render_party(t, f):
    st.subheader("האם מדינות קיבלו יותר כשהנשיא היה ממפלגתן?")
    st.markdown(PARTY_FINDING)
    pm = D.party_money(t, f)
    dollars, share = st.columns(2, gap="medium")[::-1]           # RTL: the dollars first, on the right
    dollars.plotly_chart(party_figure(pm, "perYear", "מימון פדרלי בממוצע לשנה", _money), use_container_width=True, theme=None,
                         key="party_money")
    share.plotly_chart(party_figure(pm, "federalShare", "החלק הפדרלי מהנזק המוערך", _pct, top=1.1), use_container_width=True,
                       theme=None, key="party_share")
    if pm.president.nunique() == 1:
        st.caption(f"בטווח השנים שנבחר היה רק {PRESIDENT_LABELS[pm.president.iloc[0]]}, ולכן אין למה להשוות.")
    st.markdown(PARTY_LIMITS)
