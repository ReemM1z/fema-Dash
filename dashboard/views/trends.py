"""View 1 - trends over time (T1, T3).

Chart A = alternative 1A: three timelines with the selected years shaded: declarations by type for every
year 1953-2026, then damage and federal funding in $ and federal share on a shared axis from MONEY_FROM, where the
money data starts. A switch replaces it with an indexed line
chart (declarations, damage and federal funding on one log axis, mean of INDEX_BASE_YEARS = 100), so the three
trends can be compared on one scale. A horizontal box brush on either sets the global year range. Chart B = the
linked scatter from 1B: damage per year (log) against federal share, years inside the selected range coloured by
year (points only: order is in the colour). Figure builders are pure; render() draws the section.
"""
import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from dashboard.config import (AXIS, CONTEXT_COLOR, DAMAGE_COLOR, DECL_COLORS, DECL_LABELS, DECL_TYPES,
                              FEDERAL_COLOR, FIRST_YEAR, FUNDING_INCOMPLETE_FROM, INDEX_BASE_YEARS, INDEX_SMOOTH,
                              INK, INK_2, LAST_YEAR,
                              MONEY_FROM, PARTIAL_YEAR, SELECTION_FILL, SEQUENTIAL_BLUE, SURFACE, base_layout,
                              fmt_money, style_axes)
from dashboard.data import Filters, yearly_declarations, yearly_money
from dashboard import config as C


def _rtl(text):
    """RTL embedding (RLE..PDF): Plotly draws SVG text LTR, which moves "(DR)" or ")" to the wrong end of Hebrew."""
    return f"\u202b{text}\u202c"


DAMAGE_LABEL = _rtl("נזק (עלות שיקום מוערכת)")
FEDERAL_LABEL = "מימון פדרלי"
SHARE_LABEL = "חלק פדרלי"
STANDARD_SHARE = 0.75
_STEPS = [c for _, c in SEQUENTIAL_BLUE[3:]]  # palest steps dropped: they vanish on white beside the gray context
YEAR_SCALE = [[i / (len(_STEPS) - 1), c] for i, c in enumerate(_STEPS)]
NOTE_FONT = dict(size=12, color=INK_2)

EXPLAIN_A = """
- **מה רואים:** גרף 1: מספר ההכרזות בכל שנה לפי סוג ההכרזה (1953–2026). גרף 2: הנזק (עלות השיקום המוערכת של
  התשתיות) והמימון הפדרלי שאושר. גרף 3: החלק שהממשל הפדרלי מימן מתוך הנזק. גרפים 2 ו-3 מתחילים ב-1999,
  השנה הראשונה עם נתוני כסף מלאים.
- **השאלות:** האם מספר ההכרזות, הנזק והמימון עולים יחד? האם החלק הפדרלי גדל עם השנים?
- **איך קוראים:** את הנזק ואת החלק הפדרלי משווים לאורך קו אנכי אחד. הקו המקווקו מסמן 75%, החלוקה הסטנדרטית: FEMA מממנת לפחות
  75% מעלות השיקום. במצב "מדד" שלוש הסדרות מוצגות על ציר אחד, כך שאפשר להשוות את קצב העלייה שלהן ישירות.
- **אינטראקציה:** גוררים לרוחב על הגרף כדי לבחור טווח שנים. גרירה קצרה בתוך שנה אחת בוחרת אותה בלבד. הבחירה מסננת את כל העמודים ומעדכנת את המחוון בסרגל
  הצד. מעבר עם העכבר מעל שנה מציג את הערכים שלה. לחיצה על סוג הכרזה במקרא מסתירה אותו.
"""
EXPLAIN_INDEX = (
    f"כל סדרה מחולקת בממוצע שלה בשנים {INDEX_BASE_YEARS[0]}–{INDEX_BASE_YEARS[1]} ומוכפלת ב-100, ומוחלקת בממוצע נע של "
    f"{INDEX_SMOOTH} שנים כדי ששנת שיא אחת (2017) לא תסתיר את המגמה. הציר לוגריתמי: שיפוע שווה = קצב גידול שווה. "
    f"קו מעל 100 = יותר מבשנות הבסיס. הנזק והמימון מוצגים עד {FUNDING_INCOMPLETE_FROM - 1} (אחר כך המימון עוד לא "
    "הושלם), וההכרזות עד 2025 (2026 חלקית).")
EXPLAIN_B = """
- **מה רואים:** כל נקודה היא שנה. ככל שהנקודה ימינה יותר, הנזק באותה שנה גדול יותר. ככל שהיא גבוהה יותר,
  הממשל הפדרלי מימן חלק גדול יותר מהנזק.
- **השאלה:** האם החלק הפדרלי תלוי בחומרת השנה או במדיניות? אם הנקודות עולות משמאל לימין, הממשל מממן יותר
  בשנים קשות. אם השנים האחרונות (הכחולות הכהות) גבוהות גם כשהנזק בינוני, השינוי הוא במדיניות.
- **איך קוראים:** ציר הנזק לוגריתמי, כדי ששנות שיא כמו 2017 לא ידחסו את שאר השנים. השנים בטווח הנבחר צבועות
  בכחול (כהה יותר = מאוחרת יותר), ושנים מחוץ לטווח אפורות. עיגול חלול = שנה שהמימון שלה עוד לא הושלם (2024 ואילך).
"""
MODES = ["ערכים בפועל", "מדד (השוואת מגמות)"]
LABEL_GAP_LOG = 0.07   # min vertical gap between the index chart's end labels, in log10 units (~18 px)
INDEX_SERIES = [("total", "הכרזות", DECL_COLORS["DR"], "dot"), ("damage", DAMAGE_LABEL, DAMAGE_COLOR, "solid"),
                ("federal", FEDERAL_LABEL, FEDERAL_COLOR, "solid")]


def _rgba(hex_color, alpha):
    return f"rgba({int(hex_color[1:3], 16)},{int(hex_color[3:5], 16)},{int(hex_color[5:7], 16)},{alpha})"


def _pct(x):
    return "—" if pd.isna(x) else f"{x:.1%}"


def _share_range(share):
    s = share.dropna()
    return [min(0.5, s.min() - 0.03), max(1.0, s.max() + 0.05)] if len(s) else [0.5, 1.0]


def _log_ticks(lo, hi):
    """Tick values (USD) around [lo, hi] for a log axis: 1-2-5 steps, only powers of ten past three decades."""
    exps = range(math.floor(math.log10(lo)), math.ceil(math.log10(hi)) + 1)
    steps = (1, 2, 5) if hi / lo < 1e3 else (1,)
    return [k * 10 ** e for e in exps for k in steps if lo / 1.3 <= k * 10 ** e <= hi * 1.3]


def _money_tick(v):
    for div, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if v >= div:
            return f"${v / div:g}{unit}"
    return f"${v:g}"


def timeline_figure(decl, money, years, unit=""):
    """Alternative 1A. decl = yearly_declarations (every year), money = yearly_money, years = selected (first, last);
    unit = money unit for the middle panel's title ("" = none)."""
    fig = make_subplots(rows=3, cols=1, vertical_spacing=0.1, row_heights=[0.36, 0.38, 0.26],
                        subplot_titles=[_rtl("1. מספר הכרזות האסון בשנה, לפי סוג ההכרזה"),
                                        _rtl("2. עלות השיקום המוערכת (נזק) והמימון הפדרלי בשנה"
                                             + (f", {unit}" if unit else "")),
                                        _rtl("3. החלק הפדרלי מתוך הנזק")])
    fig.for_each_annotation(lambda a: a.update(x=1, xanchor="right", font=dict(size=14, color=INK)))

    for dt in DECL_TYPES:  # DR sits on the baseline; a type with no declarations in the filter stays out of the legend
        if not decl[dt].any():
            continue
        name = _rtl(DECL_LABELS[dt])
        fig.add_bar(x=decl.year, y=decl[dt], name=name, row=1, col=1,
                    marker=dict(color=DECL_COLORS[dt], line=dict(color=SURFACE, width=1)),
                    hovertemplate=f"%{{y:,}}  {name}<extra></extra>")
    fig.add_scatter(x=decl.year, y=decl.total, mode="markers", marker=dict(opacity=0, color=SURFACE), row=1, col=1,
                    customdata=np.where(decl.year == PARTIAL_YEAR, " · שנה חלקית", ""), showlegend=False,
                    hovertemplate="%{y:,}  סה״כ הכרזות%{customdata}<extra></extra>")  # invisible: total in the hover

    m = money
    late = np.where(m.incomplete, " · מימון חלקי", "")
    # federal first: the unified hover lists traces in reverse (legend order follows the bar stack), so damage leads
    for col, label, color in (("federal", FEDERAL_LABEL, FEDERAL_COLOR), ("damage", DAMAGE_LABEL, DAMAGE_COLOR)):
        fill = dict(fill="tozeroy", fillcolor=_rgba(color, 0.12)) if col == "damage" else {}
        fig.add_scatter(x=m.year, y=m[col] / 1e9, mode="lines", line=dict(color=color, width=2), showlegend=False,
                        row=2, col=1, customdata=[f"{fmt_money(v)}  {label}{n}" for v, n in zip(m[col], late)],
                        hovertemplate="%{customdata}<extra></extra>", **fill)
    fig.add_scatter(x=m.year, y=m.federalShare, mode="lines+markers", showlegend=False, row=3, col=1,
                    line=dict(color=FEDERAL_COLOR, width=2),
                    marker=dict(size=8, color=FEDERAL_COLOR, line=dict(color=SURFACE, width=1.5)),
                    customdata=[f"{_pct(v)}  {SHARE_LABEL}{n}" for v, n in zip(m.federalShare, late)],
                    hovertemplate="%{customdata}<extra></extra>")
    fig.add_hline(y=STANDARD_SHARE, row=3, col=1, line=dict(color=INK_2, width=1.5, dash="dash"), layer="below",
                  annotation=dict(text="חלוקת עלויות סטנדרטית 75%", font=NOTE_FONT, x=0.3, xanchor="center"),
                  annotation_position="top left")   # x=0.3 of the panel: the gap between the 2001 and 2012 peaks

    fig.add_vrect(x0=years[0] - 0.5, x1=years[1] + 0.5, row="all", col=1, fillcolor=SELECTION_FILL, line_width=0,
                  layer="below")
    for r in (2, 3):  # incomplete funding: a white veil lightens 2024+ while the hover still reads the values
        fig.add_vrect(x0=FUNDING_INCOMPLETE_FROM - 0.5, x1=LAST_YEAR + 0.5, row=r, col=1, line_width=0,
                      fillcolor=_rgba(SURFACE, 0.6), layer="above")
    fig.add_annotation(x=LAST_YEAR + 0.5, y=1, xref="x2", yref="y2 domain", xanchor="right", yanchor="top",
                       text="מימון חלקי", showarrow=False, font=NOTE_FONT)
    if m.damage.max() > 0:  # direct labels at the peak: at the line ends (2026) both series sit near 0 and collide
        p = m.loc[m.damage.idxmax()]
        early = p.year < (MONEY_FROM + LAST_YEAR) / 2   # labels open towards the middle, so they stay inside the panel
        for v, label, side in ((p.damage, DAMAGE_LABEL, "bottom"), (p.federal, FEDERAL_LABEL, "top")):
            fig.add_annotation(x=p.year, y=v / 1e9, xref="x2", yref="y2", yanchor=side,
                               xanchor="left" if early else "right", xshift=20 if early else -20,
                               text=f"{fmt_money(v)}  {label}", showarrow=False, font=NOTE_FONT)
    else:
        fig.add_annotation(x=(MONEY_FROM + LAST_YEAR) / 2, y=0.5, xref="x2", yref="y2 domain", showarrow=False,
                           text="אין נתוני מימון לסינון הנוכחי", font=NOTE_FONT)

    peak = max(m.damage.max(), m.federal.max(), 0) / 1e9
    fig.update_xaxes(range=[FIRST_YEAR - 0.5, LAST_YEAR + 0.5], dtick=10, showspikes=True, spikemode="across",
                     spikethickness=1, spikedash="solid", spikecolor=AXIS)
    for r in (2, 3):   # money rows: no empty decades before the data starts
        fig.update_xaxes(range=[MONEY_FROM - 0.5, LAST_YEAR + 0.5], dtick=None, matches="x3", showticklabels=r == 3,
                         tickvals=list(range(2000, LAST_YEAR + 1, 2)), row=r, col=1)
    fig.update_xaxes(title_text="שנת ההכרזה", row=3, col=1)
    fig.update_yaxes(range=[0, peak * 1.2 or 1], tickprefix="$", ticksuffix="B", row=2, col=1)
    fig.update_yaxes(range=_share_range(m.federalShare), tickformat=".0%", row=3, col=1)
    fig.update_layout(base_layout(height=660, barmode="stack", bargap=0.15, hovermode="x unified", dragmode="select",
                                  selectdirection="h", margin=dict(l=10, r=10, t=40, b=10)))
    return style_axes(fig)


def share_scatter_figure(money, years):
    """Linked view from 1B, points only: one point per year with money, x = damage (log), y = federal share. Years outside the
    selected range in context gray; the year colour scale is fixed, so a filter never repaints a year."""
    m = money[money.damage > 0].reset_index(drop=True)
    inside = m.year.between(*years).to_numpy()
    custom = np.column_stack([m.year.astype(str), m.damage.map(fmt_money), m.federalShare.map(_pct),
                              m.federal.map(fmt_money), np.where(m.incomplete, "<br>מימון חלקי, עוד לא הושלם", "")])
    hover = (f"<b>%{{customdata[0]}}</b><br>%{{customdata[1]}}  נזק<br>%{{customdata[2]}}  {SHARE_LABEL}"
             f"<br>%{{customdata[3]}}  {FEDERAL_LABEL}%{{customdata[4]}}<extra></extra>")
    symbol = np.where(m.incomplete, "circle-open", "circle")
    year_color = dict(color=m.year[inside], colorscale=YEAR_SCALE, cmin=MONEY_FROM, cmax=LAST_YEAR, showscale=True,
                      colorbar=dict(title=dict(text="שנה"), thickness=12, len=0.8, outlinewidth=0,
                                    tickvals=list(range(2000, LAST_YEAR + 1, 5)), tickfont=dict(color=INK_2)))

    fig = go.Figure()
    for sel, color in ((~inside, dict(color=CONTEXT_COLOR)), (inside, year_color)):
        fig.add_scatter(x=m.damage[sel], y=m.federalShare[sel], mode="markers", showlegend=False,
                        customdata=custom[sel], hovertemplate=hover,
                        marker=dict(size=11, symbol=symbol[sel], line=dict(color=SURFACE, width=1.5), **color))
    s = m[inside]
    if len(s):  # selective labels: first and last selected year, max damage, max and min share
        picks = {s.year.min(), s.year.max(), s.loc[s.damage.idxmax(), "year"],
                 s.loc[s.federalShare.idxmax(), "year"], s.loc[s.federalShare.idxmin(), "year"]}
        for r in s[s.year.isin(picks)].itertuples():
            fig.add_annotation(x=math.log10(r.damage), y=r.federalShare, text=str(r.year), yshift=13,
                               showarrow=False, font=NOTE_FONT)  # log axis: annotations take log10(x)
    ref_line = dict(color=INK_2, width=1.5, dash="dash")
    fig.add_hline(y=STANDARD_SHARE, line=ref_line, layer="below")
    # The cloud reaches both ends of the 75% line, so its name goes in a legend of keys (no data, no hover)
    keys = [("שנה מחוץ לטווח הנבחר", (~inside).any(), dict(mode="markers", marker=dict(size=10, color=CONTEXT_COLOR))),
            (f"מימון חלקי ({FUNDING_INCOMPLETE_FROM} ואילך)", m.incomplete.any(),
             dict(mode="markers", marker=dict(size=10, symbol="circle-open", color=INK_2))),
            ("חלוקת עלויות סטנדרטית 75%", True, dict(mode="lines", line=ref_line))]
    for name, show, style in keys:
        if show:
            fig.add_scatter(x=[None], y=[None], name=_rtl(name), showlegend=True, hoverinfo="skip", **style)

    lo, hi = m.damage.min(), m.damage.max()
    ticks = _log_ticks(lo, hi)
    fig.update_xaxes(type="log", range=[math.log10(lo) - 0.12, math.log10(hi) + 0.12], tickvals=ticks,
                     ticktext=[_money_tick(v) for v in ticks], title_text=_rtl("נזק בשנה (סקאלה לוגריתמית)"))
    fig.update_yaxes(range=_share_range(m.federalShare), tickformat=".0%", title_text="החלק הפדרלי מתוך הנזק")
    fig.update_layout(base_layout(height=460, hovermode="closest", margin=dict(l=10, r=10, t=20, b=10)))
    fig.update_layout(hoverlabel=dict(bgcolor=SURFACE, bordercolor=AXIS, font=dict(color=INK)),
                      legend=dict(x=1, xanchor="right", itemclick=False, itemdoubleclick=False))  # keys, not toggles
    return style_axes(fig)


def index_series(decl, money):
    """Index mode data: per year, raw value and smoothed index (mean of INDEX_BASE_YEARS = 100) of total
    declarations (through LAST_YEAR - 1, the last full year) and of damage and federal (through the last year
    with complete funding). Columns: year, <col>, <col>_index for total, damage, federal."""
    b0, b1 = INDEX_BASE_YEARS
    cut = {"total": LAST_YEAR - 1, "damage": FUNDING_INCOMPLETE_FROM - 1, "federal": FUNDING_INCOMPLETE_FROM - 1}
    df = decl[["year", "total"]].merge(money[["year", "damage", "federal"]], on="year", how="left")
    df = df[df.year.between(MONEY_FROM, LAST_YEAR)].reset_index(drop=True)
    for col, last in cut.items():
        v = df[col].where(df.year <= last)
        base = v[df.year.between(b0, b1)].mean()
        smooth = v.rolling(INDEX_SMOOTH, center=True, min_periods=1).mean().where(v.notna())
        df[col] = v
        df[f"{col}_index"] = smooth / base * 100 if base and base > 0 else np.nan
    return df


def index_figure(decl, money, years):
    """Indexed line chart (lecture: indexed line charts): declarations, damage and federal funding on one log
    axis, each = 100 at the mean of INDEX_BASE_YEARS, smoothed; direct labels at the line ends, no legend."""
    df = index_series(decl, money)
    fig = go.Figure()
    ends = []   # (log10 y at the line end, x, label, color) for the direct labels
    for col, label, color, dash in INDEX_SERIES:
        d = df[df[f"{col}_index"].notna()]
        y = d[f"{col}_index"].where(lambda v: v > 0)   # a log axis has no zero: those years are gaps in the line
        if y.isna().all():
            continue
        raw = [f"{v:,.0f}" for v in d[col]] if col == "total" else [fmt_money(v) for v in d[col]]
        fig.add_scatter(x=d.year, y=y, mode="lines", name=label, showlegend=False,
                        line=dict(color=color, width=2.5, dash=dash),
                        customdata=np.column_stack([raw]),
                        hovertemplate=f"%{{y:.0f}}  מדד {label}  (%{{customdata[0]}})<extra></extra>")
        end = y.last_valid_index()
        ends.append([math.log10(y[end]), d.year[end], label, color])
    ends.sort()
    for i in range(1, len(ends)):   # labels whose line ends sit close together are pushed apart (log units)
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + LABEL_GAP_LOG)
    for y, x, label, color in ends:
        fig.add_annotation(x=x, y=y, text=_rtl(label), xanchor="left", xshift=6, showarrow=False,
                           font=dict(size=12, color=color))
    fig.add_hline(y=100, line=dict(color=INK_2, width=1.5, dash="dash"), layer="below",
                  annotation=dict(text=_rtl(f"100 = ממוצע {INDEX_BASE_YEARS[0]}–{INDEX_BASE_YEARS[1]}"), font=NOTE_FONT),
                  annotation_position="top left")
    fig.add_vrect(x0=years[0] - 0.5, x1=years[1] + 0.5, fillcolor=SELECTION_FILL, line_width=0, layer="below")
    vals = df[[f"{c}_index" for c, *_ in INDEX_SERIES]].stack()
    vals = vals[vals > 0]
    lo, hi = (vals.min(), vals.max()) if len(vals) else (50, 200)
    ticks = [v for v in (10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000) if lo / 1.5 <= v <= hi * 1.5]
    fig.update_yaxes(type="log", range=[math.log10(min(lo, 100)) - 0.1, math.log10(max(hi, 100)) + 0.1],
                     tickvals=ticks, title_text=_rtl("מדד (סקאלה לוגריתמית)"))
    fig.update_xaxes(range=[MONEY_FROM - 0.5, LAST_YEAR + 2.5], tickvals=list(range(2000, LAST_YEAR + 1, 2)),
                     title_text="שנת ההכרזה",
                     showspikes=True, spikemode="across", spikethickness=1, spikedash="solid", spikecolor=AXIS)
    fig.update_layout(base_layout(height=480, hovermode="x unified", dragmode="select", selectdirection="h",
                                  margin=dict(l=10, r=60, t=20, b=10)))
    return style_axes(fig)


def index_table(decl, money):
    df = index_series(decl, money)
    df = df[df[["total_index", "damage_index", "federal_index"]].notna().any(axis=1)]
    num = lambda s: s.map(lambda v: "—" if pd.isna(v) else f"{v:,.0f}")
    return pd.DataFrame({"שנה": df.year, "הכרזות": num(df.total), "מדד הכרזות": num(df.total_index),
                         "נזק": df.damage, "מדד נזק": num(df.damage_index),
                         "מימון פדרלי": df.federal, "מדד מימון": num(df.federal_index)})


def timeline_table(decl, money):
    df = decl.merge(money, on="year", how="left")
    note = np.select([df.partial.eq(True), df.incomplete.eq(True)], ["שנה חלקית, מימון חלקי", "מימון חלקי"], "")
    return pd.DataFrame({"שנה": df.year, **{DECL_LABELS[d]: df[d] for d in DECL_TYPES}, "סה״כ הכרזות": df.total,
                         "נזק": df.damage, "מימון פדרלי": df.federal, "חלק פדרלי": df.federalShare, "הערה": note})


def scatter_table(money, years):
    m = money[money.damage > 0]
    return pd.DataFrame({"שנה": m.year, "נזק": m.damage, "חלק פדרלי": m.federalShare, "מימון פדרלי": m.federal,
                         "בטווח הנבחר": np.where(m.year.between(*years), "כן", "לא"),
                         "הערה": np.where(m.incomplete, "מימון חלקי", "")})


TABLE_FORMATS = {"נזק": fmt_money, "מימון פדרלי": fmt_money, "חלק פדרלי": _pct}


def _show_table(df):
    # st.dataframe draws a missing number as "None" whatever the Styler says: a column with gaps goes in as text ("—")
    fmts = {c: f for c, f in TABLE_FORMATS.items() if c in df.columns}
    text = {c: df[c].map(lambda v, f=f: "—" if pd.isna(v) else f(v)) for c, f in fmts.items() if df[c].isna().any()}
    st.dataframe(df.assign(**text).style.format({c: f for c, f in fmts.items() if c not in text}),
                 hide_index=True, use_container_width=True)


def _on_timeline_select():
    """Box brush on the timeline -> global "year_range". Callbacks run before the rerun, so setting the slider's
    key is allowed. Empty selections (a double-click clears the box) change nothing."""
    sel = st.session_state["timeline_chart"]["selection"]
    xs = [p["x"] for p in sel.get("points", []) if p.get("x") is not None]
    if xs:
        lo, hi = round(min(xs)), round(max(xs))
    else:  # the damage and federal rows are line-only traces: Plotly selects no points there, only the box
        box = [x for b in sel.get("box", []) for x in b.get("x", [])]
        if not box:
            return
        lo, hi = math.ceil(min(box)), math.floor(max(box))
        if lo > hi:  # a short drag inside one year: that year alone, never a silent no-op
            lo = hi = round((min(box) + max(box)) / 2)
    lo, hi = max(int(lo), FIRST_YEAR), min(int(hi), LAST_YEAR)
    if lo <= hi:
        st.session_state["year_range"] = (lo, hi)


def render(t: dict, f: Filters) -> None:
    st.header("מגמות לאורך זמן: האם ההכרזות עולות יחד עם הנזק והמימון?", anchor="trends")
    st.markdown(C.finding("trends"))
    st.markdown("מספר הכרזות האסון בשנה זינק מאז שנות ה-50. החלק הזה בודק אם גם הנזק לתשתיות הציבוריות והמימון "
                "הפדרלי גדלו באותו קצב, או שהעלייה משקפת שינוי במדיניות ההכרזה והמימון.")
    decl, money = yearly_declarations(t, f), yearly_money(t, f)
    if decl.total.sum() == 0:
        st.info("אין הכרזות שמתאימות למסננים שנבחרו. שנו את המסננים בסרגל הצד.")
        return
    has_money = bool(money.damage.gt(0).any())
    y0, y1 = f.years
    span = f"{y0}–{y1}" if y0 < y1 else str(y0)

    st.subheader("הכרזות, נזק ומימון לאורך השנים")
    st.markdown(EXPLAIN_A)
    indexed = st.radio("הצגה", MODES, horizontal=True, key="timeline_mode") == MODES[1]
    unit = f"דולרים של {C.CPI_BASE_YEAR}" if f.real_dollars else "דולרים נומינליים"
    no_index = False
    if indexed:
        st.caption(EXPLAIN_INDEX)
        idx = index_series(decl, money)
        missing = [label for col, label, *_ in INDEX_SERIES if not idx[f"{col}_index"].gt(0).any()]
        no_index = len(missing) == len(INDEX_SERIES)
        if no_index:  # no line to draw: the note alone, no empty axes under it
            st.info("אין מדד לאף סדרה בבחירה הזו, כי אין לה נתונים בשנות הבסיס "
                    f"{INDEX_BASE_YEARS[0]}–{INDEX_BASE_YEARS[1]}. עברו ל'ערכים בפועל' או שנו את המסננים.")
        elif missing:
            st.info(f"אין מדד לסדרות האלה, כי אין להן נתונים בשנות הבסיס: {', '.join(missing)}.")
    else:
        st.caption(f"הטווח הנבחר ({span}) מוצלל באפור. אסונות מ-{FUNDING_INCOMPLETE_FROM} ואילך עדיין מקבלים מימון, "
                   f"ולכן הם מוצגים בהיר, ו-{PARTIAL_YEAR} היא שנה חלקית.")
    if not has_money:
        st.info("אין נתוני מימון לבחירה הזו: להכרזות FM אין כספי PA. מוצג רק מספר ההכרזות.")
    if not no_index:
        figure = index_figure(decl, money, f.years) if indexed else timeline_figure(decl, money, f.years, unit)
        st.plotly_chart(figure, use_container_width=True, theme=None, key="timeline_chart",
                        on_select=_on_timeline_select, selection_mode="box")
        with st.expander("הצגה כטבלה"):
            if indexed:
                _show_table(index_table(decl, money))
            else:
                _show_table(timeline_table(decl, money))

    st.subheader("חומרה או מדיניות? החלק הפדרלי מול גובה הנזק")
    st.markdown(EXPLAIN_B)
    if not has_money:
        st.info("אין נתוני מימון לבחירה הזו, ולכן אין נקודות להציג.")
        return
    if not money[money.damage.gt(0)].year.between(y0, y1).any():
        st.info(f"בטווח הנבחר ({span}) אין נתוני כסף: הם מתחילים ב-{MONEY_FROM}. "
                "הנקודות האפורות מציגות את כל שנות הכסף להקשר.")
    st.plotly_chart(share_scatter_figure(money, f.years), use_container_width=True, theme=None, key="trends_scatter")
    with st.expander("הצגה כטבלה"):
        _show_table(scatter_table(money, f.years))
