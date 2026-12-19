"""View 2 (T2): which disaster types drive the jumps in damage? Alternative 2A - stacked bars per year.

Plotly text is LTR: a line that mixes Hebrew with "$1.2B" puts the money first (it then reads right-to-left
as "label $1.2B"); lines with plain numbers or % put the Hebrew first.
"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.config import (CPI_BASE_YEAR, FUNDING_INCOMPLETE_FROM, GROUP_COLORS, GROUP_LABELS, GROUP_ORDER, INK, INK_2,
                              MONEY_FROM, PARTIAL_YEAR, SURFACE, base_layout, finding, fmt_money, style_axes)
from dashboard.data import damage_by_year_group

MODES = ["סכום ($)", "אחוז מהנזק השנתי"]
INCOMPLETE_OPACITY = 0.4   # years from FUNDING_INCOMPLETE_FROM on: their color at this opacity over white
BARGAP = 0.4
LABEL_PX, CHAR_PX = 12, 6.5
PLOT_PX = 800  # shortcut: label widths are estimated for an ~800px plot (laptop); much narrower plots may touch
TOTAL_COL = "נזק כולל בשנה"

EXPLANATION = """
**מה רואים.** כל עמודה היא הנזק המוערך של שנה אחת: עלות השיקום של תשתיות ציבוריות שנפגעו באסונות שהוכרזו
באותה שנה. העמודה מחולקת לפי סוג האסון, וההוריקנים תמיד בבסיס.

**השאלה.** באילו שנים הנזק קפץ, ואיזה סוג אסון אחראי לכל קפיצה? עמודה גבוהה היא שנת קפיצה, והקטע הגדול בה
מראה מי אחראי לה. השנים עם הנזק הגבוה ביותר מסומנות בסכום הכולל ובסוג האסון המוביל.

**איך לקרוא.** העבירו את העכבר מעל קטע כדי לראות את הסכום ואת חלקו בנזק של אותה שנה. לחיצה על סוג אסון במקרא
מסתירה אותו, ולחיצה כפולה משאירה רק אותו, צמוד לבסיס (לחיצה כפולה נוספת מחזירה את כולם). במצב "אחוז מהנזק
השנתי" כל עמודה מגיעה ל-100%, וכך רואים גם סוגי אסון קטנים שנבלעים ליד השנים הגדולות.
"""


def pct(x):
    return "<1%" if 0 < x < 0.005 else f"{x:.0%}"


def money_cell(x):
    return fmt_money(x) if x else "$0"


def tint(color, a=INCOMPLETE_OPACITY):
    """A hex color at opacity a over the white surface, as an opaque hex: grid lines do not show through it."""
    return "#" + "".join(f"{round(a * int(color[i:i + 2], 16) + (1 - a) * 255):02x}" for i in (1, 3, 5))


def year_note(year):
    if year >= PARTIAL_YEAR:
        return "שנה חלקית, מימון חלקי"
    return "מימון חלקי" if year >= FUNDING_INCOMPLETE_FROM else ""


def with_shares(df):
    """Adds total (the year's damage over the shown groups) and share = damage / total (0 in an empty year)."""
    total = df.groupby("year").damage.transform("sum")
    return df.assign(total=total, share=(df.damage / total.where(total > 0)).fillna(0.0))


def peak_labels(df, n=3, plot_px=PLOT_PX):
    """Direct labels for the n highest-damage years, largest first: year, total, dominant group, text and the x
    on which the label is centred. A label sits over its bar or slides sideways to clear a taller bar and the
    larger years' labels; when it cannot, it is dropped. Widths are estimated for a plot_px-wide plot."""
    totals = df.groupby("year").damage.sum()
    cols = ["year", "total", "disasterGroup", "text", "x"]
    if not (totals > 0).any():
        return pd.DataFrame(columns=cols)
    dominant = df.loc[df.groupby("year").damage.idxmax()].set_index("year").disasterGroup
    single = df.disasterGroup.nunique() == 1   # the legend already names the only group
    lo, hi, year_px = totals.index.min() - 0.5, totals.index.max() + 0.5, plot_px / len(totals)
    bar = (1 - BARGAP) / 2                     # half a bar, in years
    kept = []
    for year, total in totals[totals > 0].nlargest(n).items():
        money, group = fmt_money(total), GROUP_LABELS[dominant[year]]
        text = f"<b>{money}</b>" + ("" if single else f"<br><span style='color:{INK_2}'>{group}</span>")
        half = CHAR_PX * max(len(money), 0 if single else len(group)) / 2 / year_px
        taller = totals.index[totals > total]
        for x in (year, year - bar + half, year + bar - half):   # centred, starting at the bar, ending at it
            x = min(max(x, lo + half), hi - half)
            if (all(abs(x - z) >= half + bar for z in taller)
                    and all(abs(x - k[4]) >= half + k[5] or abs(total - k[1]) >= 0.12 * totals.max() for k in kept)):
                kept.append((year, total, dominant[year], text, x, half))
                break
    return pd.DataFrame([k[:5] for k in kept], columns=cols)


def damage_figure(df, percent=False, unit=""):
    """Stacked bars of damage per year by disaster group (GROUP_ORDER from the baseline); percent=True stacks each
    year's shares to 100%. Years from FUNDING_INCOMPLETE_FROM on are tinted; peak years get direct labels."""
    df = with_shares(df)
    years = sorted(df.year.unique())
    scale, unit_suffix = (1e9, "B") if df.total.max() >= 1e9 else (1e6, "M")
    note = df.year.map(year_note)
    df = df.assign(damage_txt=df.damage.map(fmt_money), share_txt=df.share.map(pct),
                   total_txt=df.total.map(fmt_money), note=np.where(note != "", "<br>" + note, ""))
    fig = go.Figure()
    for g in [g for g in GROUP_ORDER if g in set(df.disasterGroup)]:
        d = df[df.disasterGroup == g]
        y = d.share if percent else d.damage / scale
        fig.add_bar(
            x=d.year, y=y.where(d.damage > 0), name=GROUP_LABELS[g], uid=g, legendgroup=g,
            marker=dict(color=np.where(d.year >= FUNDING_INCOMPLETE_FROM, tint(GROUP_COLORS[g]), GROUP_COLORS[g]),
                        line=dict(color=SURFACE, width=1)),
            customdata=d[["damage_txt", "share_txt", "total_txt", "note"]].to_numpy(),
            hovertemplate=("%{x} · " + GROUP_LABELS[g] + "<br><b>%{customdata[0]}</b> נזק"
                           "<br>חלק מהנזק השנתי: %{customdata[1]}<br>%{customdata[2]} נזק כולל בשנה"
                           "%{customdata[3]}<extra></extra>"),
            hoverlabel=dict(align="right"))

    if not percent:
        # Labels are text traces in their dominant group's legendgroup (annotations would pin the autorange):
        # hiding or isolating a group in the legend then drops its labels and rescales the axis.
        for i, r in enumerate(peak_labels(df).itertuples()):
            fig.add_scatter(
                x=[r.x], y=[r.total / scale], mode="text", textposition="top center", cliponaxis=False,
                text=[r.text], textfont=dict(size=LABEL_PX, color=INK), legendgroup=r.disasterGroup,
                showlegend=False, hoverinfo="skip", uid=f"label {i}")
    if years and years[-1] >= FUNDING_INCOMPLETE_FROM:  # tinted years always sit at the right end
        first = max(years[0], FUNDING_INCOMPLETE_FROM)
        span = str(first) if first == years[-1] else f"{first}-{years[-1]}"
        fig.add_annotation(x=years[-1] + 0.5, xanchor="right", y=0, yref="paper", yanchor="top", yshift=-24,
                           text=f"מימון חלקי: {span}", showarrow=False, font=dict(size=11, color=INK_2))

    fig.update_layout(base_layout(barmode="stack", bargap=BARGAP, barcornerradius=4, height=460,
                                  uirevision="damage_types"))
    fig.update_layout(legend_traceorder="reversed")   # read from the right (RTL): baseline group first, as in trends
    style_axes(fig)
    # the y domain leaves a strip above the plot for the tallest label (autorange ignores text)
    fig.update_yaxes(domain=[0, 0.9], uirevision="percent" if percent else "amount")
    if percent:
        fig.update_yaxes(tickformat=".0%", title="אחוז מהנזק השנתי")
    else:
        fig.update_yaxes(tickprefix="$", ticksuffix=unit_suffix, tickformat=",.1~f",
                         title="נזק מוערך (עלות שיקום)" + (f", {unit}" if unit else ""))
    fig.update_xaxes(dtick=1 if len(years) <= 15 else 2, showgrid=False, title="שנת ההכרזה")
    return fig


def damage_table(df, percent=False):
    """Years x groups (Hebrew headers, GROUP_ORDER) as money or shares, plus the year's total damage."""
    df = with_shares(df)
    out = df.pivot(index="year", columns="disasterGroup", values="share" if percent else "damage")
    out = out[[g for g in GROUP_ORDER if g in out.columns]].rename(columns=GROUP_LABELS)
    out[TOTAL_COL] = df.groupby("year").damage.sum()
    out.index = [f"{y} ({year_note(y)})" if year_note(y) else str(y) for y in out.index]
    return out.rename_axis(index="שנה", columns=None)


def render(t, f):
    st.header("אילו סוגי אסון אחראים לקפיצות בנזק?", anchor="damage-types")
    st.markdown(finding("damage_types"))
    st.markdown(EXPLANATION)
    df = damage_by_year_group(t, f)
    if df.empty or df.damage.sum() <= 0:
        st.info(f"נתוני הנזק מתחילים ב-{MONEY_FROM}. בחרו בסרגל הצד טווח שנים שמגיע לפחות עד {MONEY_FROM}."
                if f.years[1] < MONEY_FROM else
                "אין נתוני נזק לסינון הנוכחי. בדקו את סוגי ההכרזה והאסון בסרגל הצד (להכרזות FM אין כספי PA).")
        return
    notes = []
    if f.years[0] <= 2020 <= f.years[1] and "Biological" in f.groups:  # COVID = the Biological group, all in 2020
        notes.append("הקורונה כלולה (המתג בסרגל הצד), ולכן רוב הנזק של 2020 שייך לסוג ביולוגי (קורונה)."
                     if f.include_covid else
                     "הקורונה לא כלולה כברירת מחדל. אם מפעילים אותה במתג שבסרגל הצד, היא מכסה את רוב הנזק של 2020.")
    if f.years[0] < MONEY_FROM:
        notes.append(f"נתוני הנזק מתחילים ב-{MONEY_FROM}, ולכן הגרף מתחיל בשנה זו.")
    if f.years[1] >= FUNDING_INCOMPLETE_FROM:
        notes.append(f"העמודות מ-{FUNDING_INCOMPLETE_FROM} ואילך בהירות יותר: האסונות האלה עדיין מקבלים מימון, והנזק "
                     "שלהם עוד יגדל" + (f", ו-{PARTIAL_YEAR} היא שנה חלקית." if f.years[1] >= PARTIAL_YEAR else "."))
    if notes:
        st.caption("  \n".join(notes))
    percent = st.radio("הצגת הנזק", MODES, horizontal=True, key="damage_mode") == MODES[1]
    unit = f"דולרים של {CPI_BASE_YEAR}" if f.real_dollars else "דולרים נומינליים"
    st.plotly_chart(damage_figure(df, percent, unit), use_container_width=True, theme=None, key="damage_chart")
    if df[(df.year == 2001) & (df.disasterGroup == "Fire")].damage.sum() > 1e9:  # DR-1391-NY, filed as Fire
        st.caption("הנזק משריפות ב-2001 הוא כמעט כולו מתקפת 11 בספטמבר בניו יורק, ש-FEMA רשמה כאסון מסוג Fire "
                   "(Fires and Explosions).")
    with st.expander("הצגה כטבלה"):
        table = damage_table(df, percent)
        groups = [c for c in table.columns if c != TOTAL_COL]
        st.dataframe(table.style.format(pct if percent else money_cell, subset=groups)
                     .format(money_cell, subset=[TOTAL_COL]), use_container_width=True)
