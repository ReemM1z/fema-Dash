"""View 2 (T2): which disaster types drive the jumps in damage? A year x disaster-type matrix of circles,
sized by damage (report 3.6: replaced the stacked bars of 2A, which repeated view 1).

Plotly text is LTR: a line that mixes Hebrew with "$1.2B" puts the money first (it then reads right-to-left
as "label $1.2B"); lines with plain numbers or % put the Hebrew first.
"""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from dashboard.config import (AXIS, CPI_BASE_YEAR, FUNDING_INCOMPLETE_FROM, GROUP_COLORS, GROUP_LABELS, GROUP_ORDER, INK,
                              INK_2, MONEY_FROM, PARTIAL_YEAR, SURFACE, base_layout, finding, fmt_money, style_axes)
from dashboard.data import damage_by_year_group

MODES = ["סכום ($)", "אחוז מהנזק השנתי"]
INCOMPLETE_OPACITY = 0.4   # years from FUNDING_INCOMPLETE_FROM on: their color at this opacity over white
LABEL_PX = 36                # the two label lines over a circle
MAX_D, MAX_D_SHARE = 46, 34  # largest circle; shares are often large in neighbouring years, so about one column wide
POWER, POWER_SHARE = 0.3, 0.5  # diameter = value ** power. 0.5 = true area, but damage spans $2M-$110B, which would
#                              draw half of the circles at MIN_D; 0.3 separates them and keeps the jumps
MIN_D = 3                    # smaller circles would be invisible; the caption states the limit
ROW_PX = MAX_D + LABEL_PX + 2  # a label fits between two largest circles, one above the other
KEY_PX, KEY_GAP_PX = 70, 24  # strip above the rows: the size key, then room for the top row's labels
MARGIN_T, MARGIN_B = 10, 60
TOTAL_COL = "נזק כולל בשנה"

EXPLANATION = """
**מה רואים.** כל שורה היא סוג אסון וכל עמודה היא שנה. ככל שהעיגול גדול יותר, הנזק המוערך גדול יותר: עלות
השיקום של תשתיות ציבוריות שנפגעו באסונות מהסוג הזה, שהוכרזו באותה שנה. המקרא שמעל הגרף מראה איזה סכום כל גודל מייצג.

**השאלה.** באילו שנים הנזק קפץ, ואיזה סוג אסון אחראי לכל קפיצה? עיגול גדול הוא קפיצה: העמודה שלו אומרת מתי,
והשורה אומרת מי אחראי. השנה והסכום כתובים מעל העיגולים הגדולים ביותר, ומעל
שנת השיא של כל סוג אסון.

**איך לקרוא.** קריאה לאורך שורה מראה אם סוג אסון פוגע כל שנה או רק בשנים בודדות. מעבר עם העכבר על עיגול מציג את
הסכום ואת חלקו בנזק של אותה שנה. במצב "אחוז מהנזק השנתי" שטח העיגול הוא החלק של הסוג בנזק של אותה שנה, וכך
רואים מי הוביל גם בשנים רגועות.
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


def peak_cells(df, n=3):
    """Index of the circles to label, largest first: the n largest, and the largest of every disaster type. One next
    to a larger labelled circle in its row is skipped, because the two labels would overlap."""
    df = df[df.damage > 0].sort_values("damage", ascending=False)
    kept = []
    for r in df[(np.arange(len(df)) < n) | ~df.disasterGroup.duplicated()].itertuples():
        if not any(r.disasterGroup == k.disasterGroup and abs(r.year - k.year) <= 1 for k in kept):
            kept.append(r)
    return [k.Index for k in kept]


def diameter(value, top, percent=False):
    """Circle diameter in px; top = the value of the largest circle."""
    largest, power = (MAX_D_SHARE, POWER_SHARE) if percent else (MAX_D, POWER)
    return np.maximum(largest * (value / top) ** power, MIN_D)


def size_key(top, percent=False):
    """Values and labels of the size key, largest first: the round amounts that are drawn above MIN_D."""
    if percent:
        return [1, 0.5, 0.25, 0.1], ["100%", "50%", "25%", "10%"]
    values = [v for v in 10.0 ** np.arange(np.floor(np.log10(top)), 0, -1) if diameter(v, top) > MIN_D][:4]
    return values, [fmt_money(v).replace(".0", "") for v in values]


def damage_figure(df, percent=False):
    """Year x disaster-group matrix (GROUP_ORDER top-down); circle size = damage, or with percent=True the group's
    share of its year, with a size key above. Years from FUNDING_INCOMPLETE_FROM on are tinted; peak_cells get direct labels."""
    df = with_shares(df)
    years = sorted(df.year.unique())
    groups = [g for g in GROUP_ORDER if g in set(df.disasterGroup)]
    note = df.year.map(year_note)
    top = 1 if percent else df.damage.max()
    df = df.assign(damage_txt=df.damage.map(fmt_money),
                   share_txt=df.share.map(pct), total_txt=df.total.map(fmt_money),
                   note=np.where(note != "", "<br>" + note, ""), label="")
    if not percent:
        peaks = peak_cells(df)
        df.loc[peaks, "label"] = [f"{r.year}<br><b>{r.damage_txt}</b>" for r in df.loc[peaks].itertuples()]
    fig = go.Figure()
    for g in groups:
        # largest first, so a big circle never hides its small neighbours
        d = df[(df.disasterGroup == g) & (df.damage > 0)].sort_values("damage", ascending=False)
        fig.add_scatter(
            x=d.year, y=[GROUP_LABELS[g]] * len(d), name=GROUP_LABELS[g], uid=g, mode="markers+text",
            marker=dict(size=diameter(d.share if percent else d.damage, top, percent), opacity=1,
                        color=np.where(d.year >= FUNDING_INCOMPLETE_FROM, tint(GROUP_COLORS[g]), GROUP_COLORS[g]),
                        line=dict(color=SURFACE, width=1)),
            text=d.label, textposition="top center", textfont=dict(size=12, color=INK), cliponaxis=False,
            customdata=d[["damage_txt", "share_txt", "total_txt", "note"]].to_numpy(),
            hovertemplate=("%{x} · " + GROUP_LABELS[g] + "<br><b>%{customdata[0]}</b> נזק"
                           "<br>חלק מהנזק השנתי: %{customdata[1]}<br>%{customdata[2]} נזק כולל בשנה"
                           "%{customdata[3]}<extra></extra>"),
            hoverlabel=dict(align="right"))
    values, texts = size_key(top, percent)
    fig.add_scatter(
        x=[0.88 - 0.15 * i for i in range(len(values))], y=[0] * len(values), xaxis="x2", yaxis="y2", uid="size key",
        mode="markers+text", text=texts, textposition="middle right", textfont=dict(size=12, color=INK_2),
        marker=dict(size=[diameter(v, top, percent) for v in values], opacity=1, color=AXIS, line_width=0),
        hoverinfo="skip", cliponaxis=False)
    fig.add_annotation(x=1, xref="paper", xanchor="right", y=1, yref="paper", yanchor="top", showarrow=False,
                       text="מקרא: חלק מהנזק השנתי" if percent else "מקרא: הנזק לפי גודל העיגול",
                       font=dict(size=13, color=INK))
    if years and years[-1] >= FUNDING_INCOMPLETE_FROM:  # tinted years always sit at the right end
        first = max(years[0], FUNDING_INCOMPLETE_FROM)
        span = str(first) if first == years[-1] else f"{first}-{years[-1]}"
        fig.add_annotation(x=years[-1] + 0.5, xanchor="right", y=0, yref="paper", yanchor="top", yshift=-24,
                           text=f"מימון חלקי: {span}", showarrow=False, font=dict(size=11, color=INK_2))

    paper = ROW_PX * len(groups) + KEY_GAP_PX + KEY_PX
    fig.update_layout(base_layout(height=paper + MARGIN_T + MARGIN_B, showlegend=False,
                                  margin=dict(l=10, r=10, t=MARGIN_T, b=MARGIN_B), hovermode="closest",
                                  uirevision="damage_types"))
    style_axes(fig)
    fig.update_layout(
        yaxis=dict(type="category", categoryorder="array", categoryarray=[GROUP_LABELS[g] for g in groups],
                   range=[len(groups) - 0.5, -0.5], tickfont_color=INK, ticks="",
                   domain=[0, ROW_PX * len(groups) / paper]),
        xaxis=dict(dtick=1 if len(years) <= 15 else 2, showgrid=False, title="שנת ההכרזה",
                   range=[years[0] - 0.7, years[-1] + 0.7]),
        # the key's circles are centred in the strip below its 20px title
        yaxis2=dict(domain=[1 - KEY_PX / paper, 1 - 20 / paper], range=[-1, 1], visible=False, fixedrange=True),
        xaxis2=dict(anchor="y2", range=[0, 1], visible=False, fixedrange=True))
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
        notes.append(f"העיגולים מ-{FUNDING_INCOMPLETE_FROM} ואילך בהירות יותר: האסונות האלה עדיין מקבלים מימון, והנזק "
                     "שלהם עוד יגדל" + (f", ו-{PARTIAL_YEAR} היא שנה חלקית." if f.years[1] >= PARTIAL_YEAR else "."))
    if notes:
        st.caption("  \n".join(notes))
    percent = st.radio("הצגת הנזק", MODES, horizontal=True, key="damage_mode") == MODES[1]
    unit = f"דולרים של {CPI_BASE_YEAR}" if f.real_dollars else "דולרים נומינליים"
    st.caption("שטח העיגול יחסי לחלק של סוג האסון בנזק של אותה שנה. "
               f"חלק קטן מ-{(MIN_D / MAX_D_SHARE) ** 2:.1%} מוצג כנקודה בגודל קבוע." if percent else
               f"הסכומים ב{unit}. סקלת הגדלים מרוככת כדי שיראו גם נזקים קטנים: הפער בין שני עיגולים קטן מהפער בנזק, "
               "ולכן כדאי להשוות לפי המקרא. "
               f"נזק קטן מ-{money_cell(df.damage.max() * (MIN_D / MAX_D) ** (1 / POWER))} מוצג כנקודה בגודל קבוע."
               .replace("$", "\\$"))
    st.plotly_chart(damage_figure(df, percent), use_container_width=True, theme=None, key="damage_chart")
    if df[(df.year == 2001) & (df.disasterGroup == "Fire")].damage.sum() > 1e9:  # DR-1391-NY, filed as Fire
        st.caption("הנזק משריפות ב-2001 הוא כמעט כולו מתקפת 11 בספטמבר בניו יורק, ש-FEMA רשמה כאסון מסוג Fire "
                   "(Fires and Explosions).")
    with st.expander("הצגה כטבלה"):
        table = damage_table(df, percent)
        groups = [c for c in table.columns if c != TOTAL_COL]
        st.dataframe(table.style.format(pct if percent else money_cell, subset=groups)
                     .format(money_cell, subset=[TOTAL_COL]), use_container_width=True)
