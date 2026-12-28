"""View 1 - trends over time (T1, T3).

Chart A = alternative 1A: three timelines that zoom in on the selected years: declarations by type (a switch shows every
year 1953-2026), then damage and federal funding in $ and federal share on a shared axis from MONEY_FROM, where the
money data starts. Dotted lines join the extreme years (KEY_YEARS) across the panels, and cards under them say what
happened. A switch replaces it with an indexed line
chart (declarations, damage and federal funding on one log axis, mean of INDEX_BASE_YEARS = 100), so the three
trends can be compared on one scale. A horizontal box brush on either sets the global year range. Chart B = the
linked scatter from 1B: damage per year (log) against federal share, years inside the selected range coloured by
year (points only: order is in the colour). Figure builders are pure; render() draws the section.
"""
import math
from functools import partial

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from dashboard.config import (AXIS, EVENTS, CONTEXT_COLOR, DECL_COLORS, DECL_LABELS, DECL_TYPES,
                              FIRST_YEAR, FUNDING_INCOMPLETE_FROM, GROUP_LABELS, INDEX_BASE_YEARS, INDEX_SMOOTH,
                              INK, INK_2, LAST_YEAR,
                              MONEY_FROM, PARTIAL_YEAR, SELECTION_FILL, SEQUENTIAL_BLUE, SURFACE, TREND_DAMAGE, TREND_FEDERAL, base_layout,
                              fmt_money, style_axes)
from dashboard.data import Filters, yearly_declarations, yearly_leaders, yearly_money
from dashboard import config as C
from dashboard.views import play_map


def _rtl(text):
    """RTL embedding (RLE..PDF): Plotly draws SVG text LTR, which moves "(DR)" or ")" to the wrong end of Hebrew."""
    return f"\u202b{text}\u202c"


DAMAGE_LABEL = _rtl("נזק מוערך (עלות שיקום)")
FEDERAL_LABEL = "מימון פדרלי"
SHARE_LABEL = "חלק פדרלי"
STANDARD_SHARE = 0.75
_STEPS = [c for _, c in SEQUENTIAL_BLUE[3:]]  # palest steps dropped: they vanish on white beside the gray context
YEAR_SCALE = [[i / (len(_STEPS) - 1), c] for i, c in enumerate(_STEPS)]
NOTE_FONT = dict(size=14, color=INK_2)

INTRO = ("**לא בהכרח.** מספר ההכרזות עלה מ-14 בשנה בשנות ה-50 ל-124 בסביבות שנת 2000, ומאז נשאר בערך אותו דבר. "
         "הנזק המוערך, שיש עליו נתונים רק מ-1999, המשיך לגדול.")
DATA_NOTE = (f"נתוני הכסף: 1999–2023, בלי קורונה, בדולרים של {C.CPI_BASE_YEAR}. "
             "המספרים בטקסט לא משתנים עם המסננים.")
DECL_NOTE_ZOOM = ("**עד 1999 מספר ההכרזות זינק,** מ-14 בשנה בשנות ה-50 ל-124. כדי לראות את הזינוק, הפעילו את המתג "
                  "\"כל השנים\".")
DECL_NOTE = ("**בשנות ה-50 היה רק סוג אחד של הכרזה, אסון גדול.** אחר כך נוספו חירום וסיוע בכיבוי שריפה, והם כשני שליש "
             "מהעלייה. גם מספר ההכרזות על אסון גדול עלה, מ-14 ל-53 בשנה.")
MONEY_WARNING = ("**יותר הכרזות זה לא בהכרח יותר כסף.** הכרזות כיבוי שריפה, שהן לבדן כחצי מהעלייה, לא כוללות כסף "
                 "לשיקום תשתיות. ולגבי השנים שלפני 1999 אין נתוני כסף, כך שלא ידוע אם האסונות נעשו יקרים יותר.")
MONEY_NOTE = ("**גם החלק שהממשל משלם עלה:** מ-73% בשנים 1999–2007 ל-84%–89% בשנים 2020–2023. "
              "מעבר עם העכבר על שנה בגרף 2 מראה מה קרה בה, ומה סוג האסון וסוג ההכרזה.")
# The extreme years: the three damage peaks, and 2011, the peak in declarations. Fixed numbers for the default filters;
# tests/test_findings.py recomputes them. "\\$" because Streamlit markdown reads $...$ as LaTeX.
AVERAGE_DECL = 121
KEY_NOTE = (f"**הכרזות סופרות אירועים, לא את הגודל שלהם.** בממוצע היו {AVERAGE_DECL} הכרזות בשנה (1999–2023), והנזק נקבע לפי כמה "
            "אסונות ענק. הקווים המנוקדים מחברים את אותן שנים בכל הגרפים.")
KEY_YEARS = {
    2005: ("קתרינה", "155 הכרזות  \n\\$47.9B נזק מוערך", "41 מההכרזות הן על קליטת מפונים של הוריקן קתרינה, ולכן גם מספר ההכרזות עלה. "
           "86% מנזקי ההוריקנים היו בלואיזיאנה ובמיסיסיפי."),
    2011: ("המקרה ההפוך", "242 הכרזות  \n\\$8.1B נזק מוערך", "שיא בהכרזות בלי קפיצה בנזק: 114 מהן הן סיוע בכיבוי שריפה, שלא "
           "כולל כסף לשיקום תשתיות."),
    2012: ("סנדי", "112 הכרזות  \n\\$30.5B נזק מוערך", "פחות הכרזות מהממוצע, אבל הוריקן סנדי פגע באזור צפוף: 96% מנזקי "
           "ההוריקנים היו בניו יורק ובניו ג׳רזי."),
    2017: ("מריה ואירמה", "137 הכרזות  \n\\$114.0B נזק מוערך", "מספר הכרזות קרוב לממוצע, אבל 8 מהן, על ההוריקנים בפוארטו ריקו ובאיי הבתולה, "
           "אחראיות ל-89% מהנזק של כל השנה."),
}
MODES = ["ערכים בפועל", "מדד (השוואת מגמות)"]
LABEL_GAP_LOG = 0.07   # min vertical gap between the index chart's end labels, in log10 units (~18 px)
INDEX_SERIES = [("total", "הכרזות", DECL_COLORS["DR"], "dot"), ("damage", DAMAGE_LABEL, TREND_DAMAGE, "solid"),
                ("federal", FEDERAL_LABEL, TREND_FEDERAL, "solid")]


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


def _year_ticks(lo, hi):
    """Whole years on round steps, about 5-13 of them, whatever the zoom."""
    step = next((s for s in (1, 2, 5) if hi - lo <= 13 * s), 10)
    return [y for y in range(lo, hi + 1) if y % step == 0]


def leader_lines(year, leader):
    """What drove one year's damage, as hover lines: the event (for the years in EVENTS), the disaster type and the
    declaration type with the most damage. leader = a row of yearly_leaders."""
    event = EVENTS.get((year, leader.group))
    lines = [f"<b>{_rtl(f'מה קרה: {event.what}')}</b>"] if event else []
    return "<br>".join(lines + [
        _rtl(f"סוג האסון המרכזי: {GROUP_LABELS[leader.group]}, {leader.groupShare:.0%} מהנזק"),
        _rtl(f"סוג ההכרזה: {DECL_LABELS[leader.declType]}, {leader.declShare:.0%} מהנזק")])


def timeline_figure(decl, money, years, unit="", leaders=None, all_years=False):
    """Alternative 1A. decl = yearly_declarations (every year), money = yearly_money, years = selected (first, last): the
    panels show only them (the money from MONEY_FROM on). all_years = the first panel shows every year.
    unit = money unit for the middle panel's title ("" = none); leaders = yearly_leaders, for the middle panel's hover."""
    first, last = (FIRST_YEAR, LAST_YEAR) if all_years else years
    money_first, money_last = max(years[0], MONEY_FROM), max(years[1], MONEY_FROM)
    in_range = decl[decl.year.between(*years)]
    full = in_range[in_range.year < PARTIAL_YEAR]
    decl, money = decl[decl.year.between(first, last)], money[money.year.between(*years)]
    fig = make_subplots(rows=3, cols=1, vertical_spacing=0.14, row_heights=[0.36, 0.38, 0.26],
                        subplot_titles=[_rtl("1. מספר הכרזות האסון בשנה, לפי סוג ההכרזה"),
                                        _rtl("2. עלות השיקום (נזק מוערך) והמימון הפדרלי בשנה"
                                             + (f", {unit}" if unit else "")),
                                        _rtl("3. החלק הפדרלי מתוך הנזק המוערך")])
    fig.for_each_annotation(lambda a: a.update(x=1, xanchor="right", font=dict(size=16, color=INK)))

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
    if len(full) > 2:   # a shape and an empty legend key: a real trace would add its own points to the box brush
        average = dict(color=INK, width=1.5, dash="dash")
        fig.add_shape(type="line", x0=years[0] - 0.5, x1=full.year.max() + 0.5, y0=full.total.mean(), y1=full.total.mean(),
                      line=average, row=1, col=1)
        fig.add_scatter(x=[None], y=[None], mode="lines", line=average, hoverinfo="skip", row=1, col=1,
                        name=_rtl(f"ממוצע {years[0]}–{full.year.max()}: {full.total.mean():.0f}"))

    m = money
    late = np.where(m.incomplete, " · מימון חלקי", "")
    if leaders is not None and len(leaders):   # an invisible trace that only adds its lines to the hover
        top = m[m.year.isin(leaders.index)]
        fig.add_scatter(x=top.year, y=top.damage / 1e9, mode="markers", marker=dict(opacity=0, color=SURFACE), showlegend=False,
                        row=2, col=1, customdata=[leader_lines(y, leaders.loc[y]) for y in top.year],
                        hovertemplate="%{customdata}<extra></extra>")
    # federal first: the unified hover lists traces in reverse (legend order follows the bar stack), so damage leads
    for col, label, color in (("federal", FEDERAL_LABEL, TREND_FEDERAL), ("damage", DAMAGE_LABEL, TREND_DAMAGE)):
        fill = dict(fill="tozeroy", fillcolor=_rgba(color, 0.12)) if col == "damage" else {}
        fig.add_scatter(x=m.year, y=m[col] / 1e9, mode="lines" if len(m) > 2 else "lines+markers", line=dict(color=color, width=2), showlegend=False,
                        row=2, col=1, customdata=[f"{fmt_money(v)}  {label}{n}" for v, n in zip(m[col], late)],
                        hovertemplate="%{customdata}<extra></extra>", **fill)
    fig.add_scatter(x=m.year, y=m.federalShare, mode="lines+markers", showlegend=False, row=3, col=1,
                    line=dict(color=TREND_FEDERAL, width=2),
                    marker=dict(size=8, color=TREND_FEDERAL, line=dict(color=SURFACE, width=1.5)),
                    customdata=[f"{_pct(v)}  {SHARE_LABEL}{n}" for v, n in zip(m.federalShare, late)],
                    hovertemplate="%{customdata}<extra></extra>")
    fig.add_hline(y=STANDARD_SHARE, row=3, col=1, line=dict(color=INK_2, width=1.5, dash="dash"), layer="below",
                  annotation=dict(text="חלוקת עלויות סטנדרטית 75%", font=NOTE_FONT, x=0.3, xanchor="center"),
                  annotation_position="top left")   # x=0.3 of the panel: the gap between the 2001 and 2012 peaks

    for y in KEY_YEARS:   # the same years on every panel, so that a jump can be compared across them
        for r, shown in ((1, first <= y <= last), (2, y in m.year.values), (3, y in m.year.values)):
            if shown:
                fig.add_vline(x=y, row=r, col=1, line=dict(color=INK_2, width=1, dash="dot"), layer="below")
    if money_last >= FUNDING_INCOMPLETE_FROM:
        for r in (2, 3):  # incomplete funding: a white veil lightens 2024+ while the hover still reads the values
            fig.add_vrect(x0=max(FUNDING_INCOMPLETE_FROM, money_first) - 0.5, x1=money_last + 0.5, row=r, col=1, line_width=0,
                          fillcolor=_rgba(SURFACE, 0.6), layer="above")
        fig.add_annotation(x=money_last + 0.5, y=1, xref="x2", yref="y2 domain", xanchor="right", yanchor="top",
                           text="מימון חלקי", showarrow=False, font=NOTE_FONT)
    if m.damage.max() > 0:  # direct labels at the peak: at the line ends (2026) both series sit near 0 and collide
        p = m.loc[m.damage.idxmax()]
        early = p.year < (money_first + money_last) / 2   # labels open towards the middle, so they stay inside the panel
        for v, label, side in ((p.damage, DAMAGE_LABEL, "middle"), (p.federal, FEDERAL_LABEL, "top")):
            fig.add_annotation(x=p.year, y=v / 1e9, xref="x2", yref="y2", yanchor=side,
                               xanchor="left" if early else "right", xshift=20 if early else -20,
                               text=f"{fmt_money(v)}  {label}", showarrow=False, font=NOTE_FONT,
                               bgcolor=_rgba(SURFACE, 0.85), borderpad=0)
    else:
        fig.add_annotation(x=(money_first + money_last) / 2, y=0.5, xref="x2", yref="y2 domain", showarrow=False,
                           text="אין נתוני מימון לסינון הנוכחי", font=NOTE_FONT)

    peak = max(m.damage.max(), m.federal.max(), 0) / 1e9 if len(m) else 0
    fig.update_xaxes(range=[first - 0.5, last + 0.5], tickvals=_year_ticks(first, last), showspikes=True, spikemode="across",
                     spikethickness=1, spikedash="solid", spikecolor=AXIS)
    for r in (2, 3):   # money rows: no empty decades before the data starts
        fig.update_xaxes(range=[money_first - 0.5, money_last + 0.5], matches="x3", showticklabels=r == 3,
                         tickvals=_year_ticks(money_first, money_last), row=r, col=1)
    fig.update_xaxes(title_text="שנת ההכרזה")
    fig.update_yaxes(title_text="מספר ההכרזות", row=1, col=1)
    fig.update_yaxes(range=[0, peak * 1.25 or 1], tickprefix="$", ticksuffix="B", title_text="מיליארדי דולרים", row=2, col=1)
    fig.update_yaxes(range=_share_range(m.federalShare), tickformat=".0%", title_text="החלק הפדרלי", row=3, col=1)
    fig.update_layout(base_layout(height=660, barmode="stack", bargap=0.15, hovermode="x unified", dragmode="select",
                                  selectdirection="h", margin=dict(l=85, r=10, t=40, b=10)))
    fig.update_yaxes(automargin=False)   # one left margin for the separate charts: a year sits at the same x in all of them
    return style_axes(fig)


def share_scatter_figure(money, years):
    """Linked view from 1B, points only: one point per year with money, x = damage (log), y = federal share. Years outside the
    selected range in context gray; the year colour scale is fixed, so a filter never repaints a year."""
    m = money[money.damage > 0].reset_index(drop=True)
    inside = m.year.between(*years).to_numpy()
    custom = np.column_stack([m.year.astype(str), m.damage.map(fmt_money), m.federalShare.map(_pct),
                              m.federal.map(fmt_money), np.where(m.incomplete, "<br>מימון חלקי, עוד לא הושלם", "")])
    hover = (f"<b>%{{customdata[0]}}</b><br>%{{customdata[1]}}  נזק מוערך<br>%{{customdata[2]}}  {SHARE_LABEL}"
             f"<br>%{{customdata[3]}}  {FEDERAL_LABEL}%{{customdata[4]}}<extra></extra>")
    symbol = np.where(m.incomplete, "circle-open", "circle")
    year_color = dict(color=m.year[inside], colorscale=YEAR_SCALE, cmin=MONEY_FROM, cmax=LAST_YEAR, showscale=True,
                      colorbar=dict(title=dict(text="שנה"), thickness=12, len=0.8, outlinewidth=0,
                                    tickvals=list(range(2000, LAST_YEAR + 1, 5)), tickfont=dict(color=INK_2)))

    fig = go.Figure()
    for sel, color in ((~inside, dict(color=CONTEXT_COLOR)), (inside, year_color)):
        fig.add_scatter(x=m.damage[sel], y=m.federalShare[sel], mode="markers", showlegend=False,
                        customdata=custom[sel], hovertemplate=hover,
                        marker=dict(size=13, symbol=symbol[sel], line=dict(color=SURFACE, width=1.5), **color))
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
                     ticktext=[_money_tick(v) for v in ticks], title_text=_rtl("נזק מוערך בשנה (סקאלה לוגריתמית)"))
    fig.update_yaxes(range=_share_range(m.federalShare), tickformat=".0%", title_text="החלק הפדרלי מתוך הנזק המוערך")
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
                           font=dict(size=14, color=color))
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


def panel_figure(fig, rows, height):
    """The given rows of timeline_figure as a figure of their own, so that text can sit between the panels."""
    axes = {"y" if r == 1 else f"y{r}" for r in rows}
    domains = [fig.layout["yaxis" + a[1:]].domain for a in axes]
    bottom, top = min(d[0] for d in domains), max(d[1] for d in domains)
    scale = lambda y: (y - bottom) / (top - bottom)
    notes = []
    for a in fig.layout.annotations:
        if a.yref == "paper" and bottom < a.y <= top + 1e-9:   # a panel title
            notes.append(go.layout.Annotation(a).update(y=scale(a.y)))
        elif a.yref.split()[0] in axes:
            notes.append(a)
    out = go.Figure(data=[tr for tr in fig.data if tr.yaxis in axes], layout=fig.layout)
    out.layout.annotations = notes
    out.layout.shapes = [s for s in fig.layout.shapes if s.yref.split()[0] in axes]
    for a in axes:
        axis = out.layout["yaxis" + a[1:]]
        axis.domain = [max(scale(axis.domain[0]), 0), min(scale(axis.domain[1]), 1)]
    out.update_layout(xaxis2_showticklabels=True)   # panel 2 gets its own year labels, not only panel 3
    out.update_layout(height=height, margin_b=70)   # room for the axis title
    if 1 in rows:   # the legend gets a line of its own under the title
        out.update_layout(margin_t=70)
        out.layout.annotations[0].yshift = 28
    return out


def _on_timeline_select(key="timeline_chart"):
    """Box brush on the timeline -> global "year_range". Callbacks run before the rerun, so setting the slider's
    key is allowed. Empty selections (a double-click clears the box) change nothing."""
    sel = st.session_state[key]["selection"]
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
        st.session_state["all_years"] = False   # the drag asks for these years, so the first chart zooms in too


def _key_year_cards(f):
    """What happened in the extreme years that the selection includes, first year on the right."""
    shown = [y for y in KEY_YEARS if f.years[0] <= y <= f.years[1]]
    if not shown:
        return
    st.subheader("למה הנזק קופץ בלי קפיצה במספר ההכרזות?")
    st.markdown(KEY_NOTE)
    for col, y in zip(st.columns(len(KEY_YEARS))[::-1], shown):
        name, numbers, text = KEY_YEARS[y]
        col.container(border=True, key=f"{C.CARD_KEY}_{y}").markdown(f"**{y} · {name}**\n\n{numbers}\n\n{text}")


def render(t: dict, f: Filters) -> None:
    st.markdown(INTRO)
    st.markdown(DATA_NOTE)
    decl, money = yearly_declarations(t, f), yearly_money(t, f)
    if decl.total.sum() == 0:
        st.info("אין הכרזות שמתאימות למסננים שנבחרו. שנו את המסננים בסרגל הצד.")
        return
    unit = f"דולרים של {C.CPI_BASE_YEAR}" if f.real_dollars else "דולרים נומינליים"
    st.session_state.setdefault("all_years", False)
    can_zoom = f.years != (FIRST_YEAR, LAST_YEAR)
    all_years = st.session_state["all_years"] and can_zoom
    figure = timeline_figure(decl, money, f.years, unit, yearly_leaders(t, f), all_years)

    def chart(rows, height, key):
        st.plotly_chart(panel_figure(figure, rows, height), use_container_width=True, theme=None, key=key,
                        on_select=partial(_on_timeline_select, key), selection_mode="box")

    jump_in_view = all_years or f.years[0] < MONEY_FROM
    st.subheader("מספר ההכרזות זינק עד 1999" if jump_in_view else "מאז 1999 מספר ההכרזות יציב")
    st.markdown(DECL_NOTE if jump_in_view else DECL_NOTE_ZOOM)
    if can_zoom:
        st.toggle(f"כל השנים ({FIRST_YEAR}–{LAST_YEAR}) בגרף 1", key="all_years",
                  help="כבוי: הגרף מתמקד בטווח השנים שנבחר בסרגל הצד. גרירת מלבן על הגרף בוחרת טווח חדש.")
    chart((1,), 350, "timeline_chart")

    st.subheader("מאז 1999 הנזק המוערך בשנה טיפוסית גדל בערך פי 3")
    st.markdown(MONEY_NOTE)
    if f.years[1] < MONEY_FROM:
        st.info(f"נתוני הכסף מתחילים ב-{MONEY_FROM}. כדי לראות אותם, בחרו טווח שנים שמגיע לפחות עד {MONEY_FROM}.")
    elif money[money.year.between(*f.years)].damage.gt(0).any():
        chart((2, 3), 520, "money_chart")
    else:
        st.info("אין נתוני מימון לבחירה הזו: להכרזות FM אין כספי PA.")
    st.markdown(MONEY_WARNING)
    _key_year_cards(f)
    play_map.render(t, f)
