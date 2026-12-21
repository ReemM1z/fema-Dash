"""View 3 - seasonality (T4, T5): one column per season. Top: share of each disaster type's declarations in the season.
Bottom: damage in the season's three months. (Report 3.6: replaced the month heatmap of 3A, whose January-December
axis cut the winter in two.)"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from dashboard.config import (AXIS, FUNDING_INCOMPLETE_FROM, GROUP_COLORS, GROUP_LABELS, GROUP_ORDER, INK,
                              INK_2, MONEY_FROM, MONTHS_HE, PARTIAL_YEAR, SURFACE, base_layout, finding, fmt_money, green_red, style_axes)
from dashboard.data import monthly_damage, monthly_declaration_share

MONTHS_FULL = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני",
               "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
SEASONS = {"חורף": [12, 1, 2], "אביב": [3, 4, 5], "קיץ": [6, 7, 8], "סתיו": [9, 10, 11]}   # meteorological seasons
ROW_PX, BAR_PX, GAP_PX, MARGIN_T, MARGIN_B = 34, 150, 56, 78, 50
TITLES = ["חלק ההכרזות של כל סוג אסון בכל עונה", "חלק מהנזק לפי חודש"]

EXPLANATION = """
**מה רואים.** כל טור הוא עונה. למעלה, אורך העמודה הוא אחוז ההכרזות של סוג האסון על אירועים שהתחילו באותה עונה.
כל שורה מסתכמת ל-100% לאורך ארבע העונות, כך שגם סוג נדיר מציג את הדפוס שלו, והאחוז המודגש הוא עונת השיא של הסוג.
למטה, כל עמודה היא חלקו של חודש אחד בנזק של השנים הנבחרות, ומתחת לכל עונה כתוב הסכום שלה.

**שאלות.** באיזו עונה מרוכז כל סוג אסון, ובמה הדפוסים שונים זה מזה? באילו חודשים נגרם רוב הנזק,
ואיזה חלק ממנו מרוכז בהם?

**איך לקרוא.** קריאה לאורך שורה מראה מתי סוג אסון אחד פוגע, וקריאה במורד טור מראה אילו סוגים אופייניים לעונה.
העונה נקבעת לפי חודש תחילת האירוע. מעבר עם העכבר על עמודה מציג ערכים מדויקים.
"""


def rtl(text):
    """Wrap each line in RLE..PDF: Plotly's SVG text is LTR, which scrambles Hebrew next to $1.2B, % or ()."""
    return "<br>".join(f"‫{line}‬" for line in text.split("<br>"))


def season_share(ms):
    """monthly_declaration_share -> (share, nDeclarations), each disasterGroup x season."""
    season = ms.month.map({m: s for s, months in SEASONS.items() for m in months})
    wide = ms.groupby(["disasterGroup", season])[["share", "nDeclarations"]].sum().unstack()
    groups = [g for g in GROUP_ORDER if g in wide.index]
    return wide.share.loc[groups, list(SEASONS)], wide.nDeclarations.loc[groups, list(SEASONS)]


def seasonality_figure(ms, md=None):
    """ms = monthly_declaration_share (non-empty) -> bars per type in four season columns; md = monthly_damage ->
    the season's three months below them, or None to draw the top row alone (no money in the filter)."""
    share, count = season_share(ms)
    total, best = count.sum(axis=1), share.max(axis=1)
    heights = [ROW_PX * len(share)] + ([BAR_PX] if md is not None else [])
    paper = sum(heights) + GAP_PX * (len(heights) - 1)
    fig = make_subplots(rows=len(heights), cols=4, shared_yaxes=True, row_heights=heights, horizontal_spacing=0.02,
                        vertical_spacing=GAP_PX / paper if md is not None else 0)
    month_color = dict(zip(md.month, green_red(md.share.tolist()))) if md is not None else {}
    for col, (season, months) in enumerate(SEASONS.items(), 1):
        s = share[season]
        fig.add_trace(go.Bar(
            x=s, y=[rtl(GROUP_LABELS[g]) for g in s.index], orientation="h", width=0.6, showlegend=False,
            marker=dict(color=[GROUP_COLORS[g] for g in s.index], cornerradius=4),
            text=[f"<b>{v:.0%}</b>" if v == best[g] else f"{v:.0%}" for g, v in s.items()],
            textposition="outside", cliponaxis=False, constraintext="none", textfont=dict(color=INK),
            customdata=list(zip(count[season], total)),
            hovertemplate=rtl(f"<b>%{{y}}</b><br>עונה: {season}<br>חלק מההכרזות של הסוג: %{{x:.1%}}"
                              "<br>הכרזות בעונה: %{customdata[0]:,} מתוך %{customdata[1]:,}") + "<extra></extra>"),
            row=1, col=col)
        fig.add_annotation(text=rtl(f"<b>{season}</b>") + f"<br><span style='color:{INK_2}'>"
                           + rtl(f"{MONTHS_HE[months[0] - 1]}–{MONTHS_HE[months[-1] - 1]}") + "</span>",
                           x=0.5, xref=f"x{col if col > 1 else ''} domain", y=1, yref="paper", yanchor="bottom",
                           showarrow=False, font=dict(size=13, color=INK))
        if md is not None:
            d = md.set_index("month").loc[months]
            fig.add_trace(go.Bar(
                x=[MONTHS_HE[m - 1] for m in months], y=d.share, width=0.5, showlegend=False,
                marker=dict(color=[month_color[m] for m in months], cornerradius=4), text=[f"{v:.0%}" for v in d.share],
                textposition="outside", cliponaxis=False, constraintext="none", textfont=dict(color=INK_2),
                customdata=[fmt_money(v) for v in d.damage],
                hovertemplate=rtl("<b>%{x}</b><br>חלק מהנזק: %{y:.1%}<br>נזק: %{customdata}") + "<extra></extra>"),
                row=2, col=col)
            fig.update_xaxes(title=dict(text=rtl(f"{season}: <b>{d.share.sum():.0%}</b> מהנזק"),
                                        font=dict(size=13, color=INK)), row=2, col=col)

    for r in range(len(heights)):   # panel titles, right-aligned for Hebrew reading; row 1 clears the season names
        fig.add_annotation(text=rtl(TITLES[r]), showarrow=False, font=dict(size=13, color=INK),
                           x=1, xref="paper", xanchor="right", yanchor="bottom", yshift=20 if r else 48,
                           y=fig.layout[f"yaxis{5 if r else ''}"].domain[1], yref="paper")
    fig.update_layout(base_layout(height=paper + MARGIN_T + MARGIN_B, margin=dict(l=10, r=10, t=MARGIN_T, b=MARGIN_B),
                                  dragmode=False))
    fig.update_layout(hoverlabel=dict(bgcolor=SURFACE, bordercolor=AXIS, font_color=INK, align="right"))
    style_axes(fig)
    fig.update_xaxes(range=[0, best.max() * 1.25], showgrid=False, showticklabels=False, row=1)   # room for the labels
    fig.update_yaxes(autorange="reversed", showgrid=False, showline=True, ticks="", tickfont_color=INK, row=1)
    if md is not None:
        fig.update_xaxes(showline=True, showgrid=False, ticks="", row=2)
        fig.update_yaxes(tickformat=".0%", nticks=4, range=[min(0, md.share.min()), md.share.max() * 1.2], row=2)
    return fig


def damage_summary(md, years):
    """T5 in one sentence: the (up to) 3 months with the most damage and the share they hold together."""
    top = md[md.share > 0].nlargest(3, "share")
    names = [f"ב{MONTHS_FULL[m - 1]}" for m in top.month]
    months = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " ו" + names[-1]
    first = max(years[0], MONEY_FROM)   # money before MONEY_FROM is a few % coverage, so the sentence starts there
    period = f"בשנים {first}–{years[1]}" if first != years[1] else f"בשנת {first}"
    alone = f"; {MONTHS_FULL[top.month.iloc[0] - 1]} לבדו: {top.share.iloc[0]:.0%}" if len(names) > 1 else ""
    return f"**{top.share.sum():.0%} מהנזק** {period} נגרם באסונות שהתחילו {months}{alone}."


def render(t, f):
    st.header("מתי בשנה פוגע כל סוג אסון, ומתי נגרם הנזק?", anchor="seasonality")
    st.markdown(finding("seasonality"))
    st.markdown(EXPLANATION)
    ms = monthly_declaration_share(t, f)
    if ms.empty:
        st.info("אין הכרזות שמתאימות למסננים שנבחרו. שנו את המסננים בסרגל הצד.")
        return
    md = monthly_damage(t, f)
    has_money = f.years[1] >= MONEY_FROM and md.damage.sum() > 0
    if not has_money:
        st.info(f"נתוני הנזק מתחילים ב-{MONEY_FROM}, ולכן מוצגות רק ההכרזות. כדי לראות גם את הנזק, "
                f"בחרו טווח שמגיע לפחות עד {MONEY_FROM}." if f.years[1] < MONEY_FROM else
                "אין נתוני נזק לבחירה הזו (להכרזות FM אין כספי PA), ולכן מוצגות רק ההכרזות.")
    notes = []
    if "Biological" in set(ms.disasterGroup):
        notes.append("כל הכרזות הקורונה רשומות כאירוע שהתחיל בינואר 2020, ולכן שורת הקורונה מרוכזת כולה בחורף "
                     "ועמודת הנזק של ינואר קופצת.")
    if has_money and f.years[0] < MONEY_FROM:
        notes.append(f"עמודות הנזק מתחילות ב-{MONEY_FROM}, כי לפני כן כמעט אין נתוני כסף. "
                     "חלק ההכרזות מכסה את כל הטווח.")
    if has_money and f.years[1] >= FUNDING_INCOMPLETE_FROM:
        notes.append(f"אסונות מ-{FUNDING_INCOMPLETE_FROM} ואילך עדיין מקבלים מימון, ולכן הנזק שלהם עוד יגדל.")
    if f.years[1] == PARTIAL_YEAR:
        notes.append(f"{PARTIAL_YEAR} היא שנה חלקית, ולכן חסרים בה החודשים האחרונים.")
    if notes:
        st.caption("  \n".join(notes))
    st.plotly_chart(seasonality_figure(ms, md if has_money else None), use_container_width=True,
                    theme=None, key="seasonality_chart")
    if has_money:
        st.markdown(damage_summary(md, f.years))

    with st.expander("הצגה כטבלה"):
        share = (ms.pivot(index="disasterGroup", columns="month", values="share")
                 .loc[[g for g in GROUP_ORDER if g in set(ms.disasterGroup)]].set_axis(MONTHS_HE, axis=1))
        share["הכרזות"] = ms.groupby("disasterGroup").nDeclarations.sum()
        share = share.rename(index=GROUP_LABELS).rename_axis("סוג אסון")
        st.markdown("**חלק ההכרזות של כל סוג אסון לפי חודש**")
        st.dataframe(share.style.format("{:.1%}", subset=MONTHS_HE).format("{:,}", subset=["הכרזות"]),
                     use_container_width=True)
        if has_money:
            dmg = pd.DataFrame({"חודש": MONTHS_FULL, "נזק": md.damage, "חלק מהנזק": md.share})
            st.markdown("**נזק לפי חודש תחילת האירוע**")
            st.dataframe(dmg.style.format({"נזק": fmt_money, "חלק מהנזק": "{:.1%}"}), hide_index=True,
                         use_container_width=True)
