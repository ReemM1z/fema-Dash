"""View 3 - seasonality (T4, T5), alternative 3A: month x disaster-group heatmap over month damage bars,
one figure with a shared month axis so every heatmap column sits exactly above its bar."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from dashboard.config import (AXIS, DAMAGE_COLOR, FUNDING_INCOMPLETE_FROM, GROUP_LABELS, GROUP_ORDER, INK, INK_2,
                              MONEY_FROM, MONTHS_HE, PARTIAL_YEAR, SEQUENTIAL_BLUE, SURFACE, base_layout, fmt_money,
                              style_axes)
from dashboard.data import monthly_damage, monthly_declaration_share

MONTHS_FULL = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני",
               "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
HEAT_ROW_PX, BAR_PX, GAP_PX, MARGIN_T, MARGIN_B = 34, 140, 56, 56, 30
HEAT_MIN_PX = 4 * HEAT_ROW_PX  # 1-3 rows still hold the colorbar: title + a bar with 4 ticks (shorter -> plotly throws)
ZMAX_CAP = 0.4     # heatmap color tops out here
TITLES = ["חלק ההכרזות של כל סוג אסון לפי חודש (כל שורה = 100%)", "חלק מהנזק לפי חודש (כל העמודות יחד = 100%)"]

EXPLANATION = """
**מה רואים.** למעלה מפת חום: כל שורה היא סוג אסון, וכל תא מראה כמה אחוזים מההכרזות של הסוג היו על אירועים
שהתחילו באותו חודש. כל שורה מסתכמת ל-100%, כך שגם סוג נדיר מציג את הדפוס העונתי שלו. ככל שהתא כהה יותר, הסוג
נפוץ יותר באותו חודש, והאחוז מופיע רק בחודש השיא של כל סוג. למטה, כל עמודה מראה כמה אחוזים מהנזק בשנים
הנבחרות נגרמו באסונות שהתחילו באותו חודש.

**שאלות.** T4: באילו חודשים מרוכז כל סוג אסון, ובמה הדפוסים שונים זה מזה? T5: באילו חודשים נגרם רוב הנזק,
ואיזה חלק ממנו מרוכז בהם?

**איך לקרוא.** החודש הוא חודש תחילת האירוע. ציר החודשים מעגלי: דצמבר צמוד לינואר, ולכן עונת החורף מופיעה בשני
קצותיו. כל עמודת נזק עומדת בדיוק מתחת לאותו חודש במפת החום. מעבר עם העכבר על תא או עמודה מציג ערכים מדויקים,
והמסננים בסרגל הצד (שנים, קורונה, סוג הכרזה, סוג אסון) מעדכנים את שני החלקים מיד.
"""


def rtl(text):
    """Wrap each line in RLE..PDF: Plotly's SVG text is LTR, which scrambles Hebrew next to $1.2B, % or ()."""
    return "<br>".join(f"‫{line}‬" for line in text.split("<br>"))


def seasonality_figure(ms, md=None):
    """ms = monthly_declaration_share (non-empty) -> heatmap; md = monthly_damage -> bars below it,
    or None to draw the heatmap alone (no money in the filter)."""
    groups = [g for g in GROUP_ORDER if g in set(ms.disasterGroup)]
    share = ms.pivot(index="disasterGroup", columns="month", values="share").loc[groups]
    count = ms.pivot(index="disasterGroup", columns="month", values="nDeclarations").loc[groups]
    total = count.sum(axis=1).to_numpy()
    peaks = share.where(share.eq(share.max(axis=1), axis=0)).map(lambda v: f"{v:.0%}" if v == v else "")
    zmax, ticks = float(share.to_numpy().max()), {}
    if zmax > ZMAX_CAP:   # a one-month row (COVID: 100% January) would wash every other row out; peaks keep the value
        zmax = ZMAX_CAP
        ticks = dict(tickvals=[0, ZMAX_CAP / 2, ZMAX_CAP], ticktext=["0%", f"{ZMAX_CAP / 2:.0%}", f"{ZMAX_CAP:.0%}+"])

    heights = [max(HEAT_ROW_PX * len(groups), HEAT_MIN_PX)] + ([BAR_PX] if md is not None else [])
    paper = sum(heights) + GAP_PX * (len(heights) - 1)
    fig = make_subplots(rows=len(heights), cols=1, shared_xaxes=True, row_heights=heights,
                        vertical_spacing=GAP_PX / paper)   # = GAP_PX in pixels with 2 rows
    fig.add_trace(go.Heatmap(
        x=MONTHS_HE, y=[rtl(GROUP_LABELS[g]) for g in groups], z=share.to_numpy(),
        zmin=0, zmax=zmax, colorscale=SEQUENTIAL_BLUE, xgap=2, ygap=2,
        text=peaks.to_numpy(), texttemplate="%{text}", textfont=dict(size=12),
        customdata=np.dstack([count.to_numpy(), np.repeat(total[:, None], 12, axis=1)]),
        hovertemplate=rtl("<b>%{y}</b><br>חודש: %{x}<br>חלק מההכרזות של הסוג: %{z:.1%}"
                          "<br>הכרזות בחודש: %{customdata[0]:,} מתוך %{customdata[1]:,}") + "<extra></extra>",
        # the blank last title line keeps the top tick label off the title; ypad=0 spans the bar over the rows
        colorbar=dict(title=dict(text=rtl("% מההכרזות<br>של הסוג") + "<br>&nbsp;", side="top",
                                 font=dict(size=12, color=INK_2)),
                      tickformat=".0%", nticks=4, thickness=12, outlinewidth=0, tickfont=dict(color=INK_2),
                      lenmode="pixels", len=heights[0], y=1, yanchor="top", ypad=0, **ticks)), row=1, col=1)
    if md is not None:
        top = md.share.max()
        fig.add_trace(go.Bar(
            x=MONTHS_HE, y=md.share, width=0.36, marker=dict(color=DAMAGE_COLOR, cornerradius=4),
            text=[f"{s:.0%}" if s == top else "" for s in md.share], textposition="outside", cliponaxis=False,
            constraintext="none", textfont=dict(color=INK_2), customdata=[fmt_money(v) for v in md.damage], showlegend=False,
            hovertemplate=rtl("<b>%{x}</b><br>חלק מהנזק: %{y:.1%}<br>נזק: %{customdata}") + "<extra></extra>"),
            row=2, col=1)
        fig.update_yaxes(tickformat=".0%", nticks=4, range=[min(0, md.share.min()), top * 1.2], row=2, col=1)
        fig.update_xaxes(showline=True, row=2, col=1)

    for r in range(len(heights)):   # panel titles, right-aligned for Hebrew reading; row 1 clears the top month labels
        fig.add_annotation(text=rtl(TITLES[r]), showarrow=False, font=dict(size=13, color=INK),
                           x=1, xref="paper", xanchor="right", yanchor="bottom", yshift=6 if r else 26,
                           y=fig.layout[f"yaxis{r + 1 if r else ''}"].domain[1], yref="paper")
    fig.update_layout(base_layout(height=paper + MARGIN_T + MARGIN_B, margin=dict(l=10, r=10, t=MARGIN_T, b=MARGIN_B),
                                  dragmode=False))
    fig.update_layout(hoverlabel=dict(bgcolor=SURFACE, bordercolor=AXIS, font_color=INK, align="right"))
    style_axes(fig)
    fig.update_xaxes(type="category", categoryorder="array", categoryarray=MONTHS_HE, showgrid=False, ticks="")
    fig.update_xaxes(side="top", showticklabels=True, row=1, col=1)
    fig.update_yaxes(autorange="reversed", showgrid=False, ticks="", tickfont_color=INK, row=1, col=1)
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
    st.markdown(EXPLANATION)
    ms = monthly_declaration_share(t, f)
    if ms.empty:
        st.info("אין הכרזות שמתאימות למסננים שנבחרו. שנו את המסננים בסרגל הצד.")
        return
    md = monthly_damage(t, f)
    has_money = f.years[1] >= MONEY_FROM and md.damage.sum() > 0
    if not has_money:
        st.info(f"נתוני הנזק מתחילים ב-{MONEY_FROM}, ולכן מוצגת רק מפת ההכרזות. כדי לראות גם את הנזק, "
                f"בחרו טווח שמגיע לפחות עד {MONEY_FROM}." if f.years[1] < MONEY_FROM else
                "אין נתוני נזק לבחירה הזו (להכרזות FM אין כספי PA), ולכן מוצגת רק מפת ההכרזות.")
    notes = []
    if "Biological" in set(ms.disasterGroup):
        notes.append("כל הכרזות הקורונה רשומות כאירוע שהתחיל בינואר 2020, ולכן שורת הקורונה מרוכזת כולה בינואר "
                     "ועמודת הנזק של ינואר קופצת.")
    if has_money and f.years[0] < MONEY_FROM:
        notes.append(f"עמודות הנזק מתחילות ב-{MONEY_FROM}, כי לפני כן כמעט אין נתוני כסף. "
                     "מפת ההכרזות מכסה את כל הטווח.")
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
