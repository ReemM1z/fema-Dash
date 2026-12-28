"""The playing map (end of view 1): declarations against damage on one map, year by year from FIRST_YEAR.

State colour = declarations in that year, circle = damage in that year (from MONEY_FROM). The years are Plotly frames, so play,
pause and the year slider run in the browser and keep the reader's zoom. A click on a state opens its own history below.
"""
from functools import partial

import numpy as np
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from dashboard import data as D
from dashboard.config import (CPI_BASE_YEAR, FIRST_YEAR, FUNDING_INCOMPLETE_FROM, INK, INK_2, MONEY_FROM, NO_DATA, SURFACE,
                              TREND_FEDERAL, base_layout, fmt_money, style_axes)
from dashboard.views.geography import MAP, STATE_NAMES, ChoroplethGL, LineGL, _rtl

LAST_PLAYED = FUNDING_INCOMPLETE_FROM - 1    # later years are still receiving money
OPEN_YEAR = 2017                             # shown before anyone presses play: the largest damage
FRAME_MS = 450
# Declarations: the brown family that declarations have on this page, in steps (a year has 1-3 in most states, up to 57)
BINS = [(0, "0"), (1, "1"), (2, "2"), (3, "3–5"), (6, "6–10"), (11, "11+")]
BROWNS = [NO_DATA, "#ecdcc4", "#d8b98a", "#b98d57", "#8a5f35", "#55351b"]
DAMAGE_BLUE = TREND_FEDERAL
MAX_D, MIN_D = 78, 4                         # circle diameters in px: area = damage, and the smallest that can be seen
VIEW = dict(center=dict(lon=1.5, lat=-0.5), zoom=3.3)
HEIGHT, TOP, BOTTOM = 740, 90, 180
# Off the albers-usa projection: placed in the empty sea, in map degrees. The Pacific islands share one spot.
PACIFIC = ["GU", "AS", "MP", "FM", "MH", "PW"]
OFF_MAP_AT = {"PR": (22.5, -9.5), "VI": (27, -2.5), "PAC": (-23, -4.5)}
LABEL_BELOW = {"PR": 3.5, "VI": 2.6, "PAC": 1.2}    # map degrees from the spot to its name: under the largest circle there
OFF_MAP_NAMES = {"PR": "Puerto Rico", "VI": "Virgin Islands", "PAC": "Pacific islands"}

EXPLAIN = ("**צבע המדינה הוא מספר ההכרזות שלה באותה שנה, והעיגול הוא הנזק המוערך שלה.** לחצו על ▶ וראו איך המפה נצבעת עם השנים, "
           "בזמן שהעיגולים הגדולים מופיעים רק בכמה מקומות. גלגלת העכבר מגדילה ומקטינה, גרירה מזיזה, ולחיצה על מדינה מציגה את "
           "ההיסטוריה שלה.")


@st.cache_resource(show_spinner=False)
def _states_geojson(_t):
    """One feature per state, made of its counties' polygons, and the middle of each state's largest polygon."""
    lk = _t["county_lookup"]
    state_of = dict(zip(lk.fips, lk.state))
    shapes = {}
    for ft in D.load_counties_geojson()["features"]:
        g = ft["geometry"]
        shapes.setdefault(state_of.get(ft["id"]), []).extend([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"])
    shapes.pop(None, None)
    middle = {}
    for state, polygons in shapes.items():
        rings = [np.array(p[0]) for p in polygons]
        x, y = np.array([r.mean(0) for r in rings]).T
        w = np.array([abs(np.dot(r[:-1, 0], r[1:, 1]) - np.dot(r[1:, 0], r[:-1, 1])) for r in rings])      # area of each county
        middle[state] = (float((x * w).sum() / w.sum()), float((y * w).sum() / w.sum()))
    features = [{"type": "Feature", "id": s, "properties": {}, "geometry": {"type": "MultiPolygon", "coordinates": p}}
                for s, p in sorted(shapes.items())]
    return {"type": "FeatureCollection", "features": features}, middle


def diameter(damage, top):
    """Circle diameter in px: the area is the damage, 0 for no damage."""
    v = np.clip(np.asarray(damage, dtype=float), 0, None)
    return np.where(v > 0, np.maximum(MAX_D * np.sqrt(v / top), MIN_D), 0)


def _money(year, damage):
    return f"אין נתונים לפני {MONEY_FROM}" if year < MONEY_FROM else fmt_money(damage) if damage > 0 else "$0"


def play_figure(sy, geojson, middle):
    """sy = data.state_by_year. One frame per year; the figure opens on OPEN_YEAR."""
    sy = sy.assign(place=sy.state.where(~sy.state.isin(PACIFIC), "PAC"))
    n = sy.pivot_table(index="year", columns="place", values="nDeclarations", aggfunc="sum", fill_value=0)
    damage = sy.pivot_table(index="year", columns="place", values="damage", aggfunc="sum", fill_value=0.0)
    on_map = [ft["id"] for ft in geojson["features"]]
    places = on_map + list(OFF_MAP_AT)
    years = list(range(FIRST_YEAR, LAST_PLAYED + 1))
    n, damage = (df.reindex(index=years, columns=places, fill_value=0) for df in (n, damage))    # a filter may empty some years
    names = [STATE_NAMES.get(p) or OFF_MAP_NAMES[p] for p in places]
    lon, lat = zip(*[OFF_MAP_AT.get(p) or middle[p] for p in places])
    top = max(damage.to_numpy().max(), 1.0)
    starts = [b for b, _ in BINS]

    def year_data(year):
        count, money = n.loc[year].to_numpy(), damage.loc[year].to_numpy()
        step = np.searchsorted(starts, count, side="right") - 1
        size = diameter(money, top)
        custom = [[p, name, f"{c:,}", _money(year, m)] for p, name, c, m in zip(places, names, count, money)]
        return [dict(type=f"choropleth{MAP}", z=step[:len(on_map)].tolist(), customdata=custom[:len(on_map)]),
                dict(type=f"scatter{MAP}", marker=dict(size=14, color=[BROWNS[s] for s in step[len(on_map):]]),
                     customdata=custom[len(on_map):]),
                dict(type=f"scatter{MAP}", marker=dict(size=np.where(size > 0, size + 3, 0).tolist())),
                dict(type=f"scatter{MAP}", marker=dict(size=size.tolist()), customdata=custom)]

    def header(year):
        money = damage.loc[year].sum()
        text = f"{n.loc[year].sum():,} הכרזות" + (f" · נזק מוערך {fmt_money(money)}" if year >= MONEY_FROM else f" · נתוני הנזק מתחילים ב-{MONEY_FROM}")
        return dict(text=f"<b>{year}</b><br><span style='font-size:16px'>{_rtl(text)}</span>", font=dict(size=30, color=INK),
                    x=0.985, xanchor="right", y=1, yref="container", yanchor="top", pad=dict(t=30))

    hover = "<b>%{customdata[1]}</b><br>" + _rtl("הכרזות: %{customdata[2]}") + "<br>" + _rtl("נזק מוערך: %{customdata[3]}") + "<extra></extra>"
    keep = dict(selected_marker_opacity=1, unselected_marker_opacity=1)      # a click must not fade the rest
    first = year_data(OPEN_YEAR)
    steps = len(BINS)
    fig = go.Figure([
        ChoroplethGL(geojson=geojson, featureidkey="id", locations=on_map, zmin=-0.5, zmax=steps - 0.5, marker_line_width=0,
                     colorscale=[[(i + e) / steps, c] for i, c in enumerate(BROWNS) for e in (0, 1)], hovertemplate=hover, **keep,
                     colorbar=dict(orientation="h", y=0, yanchor="top", x=0.5, len=0.6, thickness=14, outlinewidth=0,
                                   tickvals=list(range(steps)), ticktext=[label for _, label in BINS], tickfont=dict(size=14, color=INK_2),
                                   title=dict(text=_rtl("מספר ההכרזות במדינה באותה שנה"), side="top", font=dict(size=14, color=INK_2))),
                     **{k: v for k, v in first[0].items() if k != "type"}),
        LineGL(lon=lon[len(on_map):], lat=lat[len(on_map):], mode="markers",
               hovertemplate=hover, **keep, **{k: v for k, v in first[1].items() if k != "type"}),
        LineGL(lon=lon, lat=lat, mode="markers", marker=dict(color=SURFACE, **first[2]["marker"]), hoverinfo="skip"),
        LineGL(lon=lon, lat=lat, mode="markers", marker=dict(color=DAMAGE_BLUE, opacity=0.85, **first[3]["marker"]), hovertemplate=hover,
               customdata=first[3]["customdata"], **keep)])
    names_at = [(x, y - LABEL_BELOW[p]) for p, (x, y) in OFF_MAP_AT.items()]
    fig.add_trace(LineGL(lon=[x for x, _ in names_at], lat=[y for _, y in names_at], mode="text", text=list(OFF_MAP_NAMES.values()),
                         textfont=dict(size=13, color=INK), hoverinfo="skip"))
    blon, blat = D.state_borders(D.load_counties_geojson())
    fig.add_trace(LineGL(lon=blon, lat=blat, mode="lines", line=dict(color=SURFACE, width=1), hoverinfo="skip"))
    fig.data = (fig.data[0], fig.data[5], *fig.data[1:5])                     # the borders under the circles
    fig.frames = [dict(name=str(y), data=year_data(y), traces=[0, 2, 3, 4], layout=dict(title=header(y))) for y in years]

    def play(from_current):
        return [None, dict(frame=dict(duration=FRAME_MS, redraw=True), transition=dict(duration=0), mode="immediate", fromcurrent=from_current)]
    stop = dict(frame=dict(duration=0, redraw=True), transition=dict(duration=0), mode="immediate")
    fig.update_layout(base_layout(height=HEIGHT, margin=dict(l=0, r=0, t=TOP, b=BOTTOM), showlegend=False, title=header(OPEN_YEAR)),
                      hoverlabel_align="right")
    fig.update_layout({MAP: dict(style="white-bg", bounds=dict(west=-60, east=60, south=-40, north=40), **VIEW)})
    fig.update_layout(
        updatemenus=[dict(type="buttons", direction="right", showactive=False, x=0.01, xanchor="left", y=0, yanchor="top", pad=dict(t=128),
                          font=dict(size=15, color=INK), bgcolor=SURFACE, buttons=[
                              dict(label=f"▶ {_rtl(f'מ-{FIRST_YEAR}')}", method="animate", args=play(False)),
                              dict(label="❚❚", method="animate", args=[[None], stop]),
                              dict(label=f"▶ {_rtl('המשך')}", method="animate", args=play(True))])],
        sliders=[dict(active=years.index(OPEN_YEAR), x=0.02, len=0.96, y=0, yanchor="top", pad=dict(t=74), currentvalue_visible=False,
                      font=dict(size=13, color=INK_2), steps=[dict(label=str(y), method="animate", args=[[str(y)], stop]) for y in years])])
    # the size key, in the strip above the map: paper anchors with sizes in px, so it matches the circles at any width
    x = 24
    for value in (1e9, 1e10, 5e10):
        if value > top:
            break
        d = float(diameter(value, top))
        fig.add_shape(type="circle", xref="paper", yref="paper", xsizemode="pixel", ysizemode="pixel", xanchor=0, yanchor=1,
                      x0=x, x1=x + d, y0=42 - d / 2, y1=42 + d / 2, fillcolor=DAMAGE_BLUE, opacity=0.85, line_width=0)
        fig.add_annotation(xref="paper", yref="paper", x=0, y=1, xanchor="left", yanchor="middle", xshift=x + d + 3, yshift=42, showarrow=False,
                           text=fmt_money(value).replace(".0", ""), font=dict(size=14, color=INK_2))
        x += d + 58
    return fig


@st.cache_resource(show_spinner=False, max_entries=16)
def _cached_figure(f, _t):
    """One shared object per filter, not cache_data's copies: a copy lists its fields in another order, which Streamlit takes
    for a new chart, and a click would then throw away the reader's year and zoom."""
    return play_figure(D.state_by_year(_t, f), *_states_geojson(_t))


def history_figure(sy, state):
    """One state: its declarations every year (top) and its damage from MONEY_FROM on (bottom)."""
    d = sy[sy.state == state].set_index("year")[["nDeclarations", "damage"]].reindex(range(FIRST_YEAR, LAST_PLAYED + 1), fill_value=0)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12)
    fig.add_bar(x=d.index, y=d.nDeclarations, marker_color=BROWNS[3], hovertemplate=_rtl("%{x}: %{y} הכרזות") + "<extra></extra>", row=1, col=1)
    money = d[d.index >= MONEY_FROM]
    fig.add_bar(x=money.index, y=money.damage, marker_color=DAMAGE_BLUE, customdata=[_money(MONEY_FROM, v) for v in money.damage],
                hovertemplate="%{x}<br>%{customdata} נזק מוערך<extra></extra>", row=2, col=1)
    fig.add_annotation(x=(FIRST_YEAR + MONEY_FROM) / 2, y=0.5, yref="y2 domain", row=2, col=1, showarrow=False,
                       text=_rtl(f"נתוני הנזק מתחילים ב-{MONEY_FROM}"), font=dict(size=14, color=INK_2))
    fig.update_layout(base_layout(height=380, margin=dict(l=10, r=10, t=15, b=50), showlegend=False, bargap=0.2))
    style_axes(fig)
    fig.update_xaxes(range=[FIRST_YEAR - 0.7, LAST_PLAYED + 0.7])
    fig.update_xaxes(title_text="שנת ההכרזה", row=2, col=1)
    fig.update_yaxes(title_text="הכרזות", nticks=5, rangemode="tozero", row=1, col=1)
    fig.update_yaxes(title_text="נזק מוערך", tickprefix="$", exponentformat="B", nticks=5, rangemode="tozero", row=2, col=1)
    return fig


def _pick_state(key):
    """A click on a state opens its history; a second click on it closes it. The three Pacific spots have no single state."""
    points = st.session_state[key]["selection"].get("points", [])
    code = points[0]["customdata"][0] if points and points[0].get("customdata") else None
    st.session_state["play_state"] = code if code in STATE_NAMES else None


def render(t, f):
    st.subheader("ההכרזות בכל המדינות, הנזק בכמה מקומות")
    st.markdown(EXPLAIN)
    sy = D.state_by_year(t, f)
    sy = sy[sy.year <= LAST_PLAYED]
    st.caption(f"המפה מציגה תמיד את {FIRST_YEAR}–{LAST_PLAYED}, בלי קשר לטווח השנים שבמסננים; שאר המסננים חלים עליה. "
               + (f"הנזק בדולרים של {CPI_BASE_YEAR}. " if f.real_dollars else "")
               + "פוארטו ריקו, איי הבתולה ואיי האוקיינוס השקט מצוירים בצד, לא במקומם האמיתי.")
    key = "play_map_chart"
    st.plotly_chart(_cached_figure(f, t), use_container_width=True, theme=None, config={"scrollZoom": True}, key=key,
                    on_select=partial(_pick_state, key), selection_mode="points")
    options = sorted(sy.state.unique(), key=lambda s: STATE_NAMES.get(s, s))
    if st.session_state.get("play_state") not in options:      # the filters hide the picked state
        st.session_state["play_state"] = None
    state = st.selectbox("ההיסטוריה של מדינה אחת", options, index=None,
                         key="play_state", format_func=lambda s: STATE_NAMES.get(s, s), placeholder="לחצו על מדינה במפה, או בחרו כאן")
    if state:
        d = sy[(sy.state == state) & (sy.year >= MONEY_FROM)]
        everyone = sy[sy.year >= MONEY_FROM].groupby("state")[["nDeclarations", "damage"]].sum().reindex(options, fill_value=0).rank(ascending=False, method="min")
        rank = everyone.loc[state].astype(int)
        st.markdown(f"**\u2068{STATE_NAMES.get(state, state)}\u2069, {MONEY_FROM}–{LAST_PLAYED}:** {d.nDeclarations.sum():,} הכרזות (מקום "
                    f"{rank.nDeclarations} מתוך {len(everyone)} מדינות וטריטוריות), " + _money(MONEY_FROM, d.damage.sum()).replace("$", "\\$")
                    + f" נזק מוערך (מקום {rank.damage}).")
        st.plotly_chart(history_figure(sy, state), use_container_width=True, theme=None, key="play_history_chart")
