"""View 5: the central question - did the jump in declarations since 1953 come from worse damage or from policy?

A fixed analysis of the whole record without COVID, so the sidebar filters do not apply here.
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import config as C

PERIODS = [(1953, 1962), (1963, 1972), (1973, 1982), (1983, 1992), (1993, 1998),
           (1999, 2007), (2008, 2015), (2016, 2023)]
MONEY_PERIODS = PERIODS[5:]     # money data starts in 1999; 2024 on is still being funded
NAVY = "#1e3a5f"

GAO = "https://www.gao.gov/products/gao-12-838"
CRS = "https://www.everycrsreport.com/files/20170828_R42702_5c578b70adb0586f36ed3817c42aef87ded9c746.pdf"
FEDREG = "https://www.govinfo.gov/content/pkg/FR-2020-12-14/pdf/2020-27094.pdf"


def _label(a, b):
    return f"{a}–{b}"


def by_period(t):
    """Declarations per year by type, per period."""
    d = t["declarations"]
    d = d[~d.isCovid]
    rows = [d[d.year.between(a, b)].declarationType.value_counts() / (b - a + 1) for a, b in PERIODS]
    return pd.DataFrame(rows, index=[_label(*p) for p in PERIODS]).reindex(columns=C.DECL_TYPES).fillna(0)


def money_periods(t):
    """Since 1999: declarations per year, damage in the median year and the federal share, per period."""
    cpi = t["cpi_annual"].set_index("year").cpi
    y = t["yearly_combined"].set_index("year").loc[1999:2023]
    y = y.assign(real=y.damageExCovid * cpi[C.CPI_BASE_YEAR] / cpi.reindex(y.index))
    rows = []
    for a, b in MONEY_PERIODS:
        s = y.loc[a:b]
        rows.append((_label(a, b), s.nDeclarationsExCovid.mean(), s.real.median(),
                     s.federalExCovid.sum() / s.damageExCovid.sum()))
    return pd.DataFrame(rows, columns=["period", "declarations", "damage", "share"])


def _rtl(text):
    return f"\u202b{text}\u202c"    # Plotly draws SVG text left to right


def types_figure(bp):
    fig = go.Figure([go.Bar(x=bp.index, y=bp[k], name=_rtl(C.DECL_LABELS[k]), marker_color=C.DECL_COLORS[k],
                            hovertemplate="%{x}: %{y:.0f}<extra></extra>") for k in bp.columns])
    for x, total in zip(bp.index, bp.sum(axis=1)):
        fig.add_annotation(x=x, y=total, text=f"<b>{total:.0f}</b>", showarrow=False, yshift=12)
    fig.add_vline(x=4.5, line_dash="dot", line_color=C.INK_2)    # between 1993-1998 and 1999-2007
    fig.add_annotation(x=4.45, y=1, yref="paper", xanchor="right", text=_rtl("מכאן יש נתוני כסף"), showarrow=False)
    fig.update_layout(**C.base_layout(barmode="stack", height=380, barcornerradius=6,
                                      title=dict(text=_rtl("הכרזות בממוצע לשנה"), x=1, xanchor="right"),
                                      margin=dict(l=10, r=10, t=80, b=10)))
    return C.style_axes(fig)


def money_figure(x, y, title, text):
    fig = go.Figure(go.Bar(x=x, y=y, marker_color=NAVY, text=text, textposition="outside", cliponaxis=False,
                           hovertemplate="%{x}: %{text}<extra></extra>"))
    fig.update_layout(**C.base_layout(height=300, barcornerradius=6,
                                      title=dict(text=_rtl(title), x=1, xanchor="right"),
                                      margin=dict(l=10, r=10, t=60, b=10)))
    fig.update_yaxes(visible=False, range=[0, max(y) * 1.2])
    return C.style_axes(fig)


def render(t, f):
    bp, m = by_period(t), money_periods(t)
    first, last = bp.iloc[0].sum(), bp.loc["1999–2007"].sum()
    new_share = bp.loc["1999–2007", ["EM", "FM"]].sum() / (last - first)
    dr = bp.DR
    p0, p2 = m.iloc[0], m.iloc[-1]
    money = lambda v: C.fmt_money(v).replace("$", "\\$")     # Markdown reads $...$ as LaTeX

    st.markdown(f"**גם וגם, בתקופות שונות.** את הזינוק במספר ההכרזות עד 1999 מסבירה בעיקר המדיניות. "
                f"מאז 1999 המספר יציב, והנזק המוערך הוא זה שגדל.")
    st.caption(f"הנתונים: 1953–2023, בלי קורונה. נתוני הנזק המוערך והמימון מ-1999, מותאמים לאינפלציה (מחירי {C.CPI_BASE_YEAR}).")

    st.subheader(f"הזינוק: מ-{first:.0f} הכרזות בשנה ל-{last:.0f}")
    st.markdown(f"**כשני שליש מהעלייה הם סוגי הכרזה שלא היו קיימים.** חירום (EM) וסיוע בכיבוי שריפה (FM) "
                f"הם {new_share:.0%} מהעלייה. גם הכרזות אסון גדול עלו, מ-{dr.iloc[0]:.0f} ל-{dr.loc['1999–2007']:.0f} בשנה.")
    st.plotly_chart(types_figure(bp), use_container_width=True, theme=None, key="central_types")

    st.subheader("מה השתנה במדיניות")
    st.markdown(f"""
| שנה | מה קרה | מקור |
|---|---|---|
| 1970 | הכרזה ראשונה לסיוע בכיבוי שריפה | [CRS]({CRS}) |
| 1974 | נוסף סוג חדש: הכרזת חירום | [CRS]({CRS}) |
| 1986–1999 | סף הנזק להכרזה, 1 דולר לתושב, לא עודכן לאינפלציה. בכל שנה היה קל יותר לעבור אותו | [Federal Register]({FEDREG}) |
| 2009 | שינוי במדיניות השלג: ב-2010 נרשמו כאסון גדול 22 אירועים שקודם היו נרשמים כחירום | [CRS]({CRS}) |
""")
    st.markdown(f"**הסף נשאר נמוך.** משרד מבקר המדינה האמריקאי (GAO) בדק 508 הכרזות משנות הכספים 2004–2011: "
                f"44% לא היו עוברות את הסף אילו עלה עם ההכנסה לנפש, ו-25% אילו עלה עם האינפלציה מאז 1986. [GAO-12-838]({GAO})")

    st.subheader("ואולי האסונות עצמם החמירו?")
    right, left = st.columns(2)[::-1]
    with right.container(border=True):
        st.markdown(f"**מה תומך בזה.** מאז 1974 עלה מספר הדיווחים על טורנדו, ברד ורוחות, יחד עם ההכרזות. "
                    f"אוכלוסיית ארה״ב הוכפלה מ-1953, ולכן יש יותר מה להרוס. [CRS]({CRS})")
    with left.container(border=True):
        st.markdown(f"**למה זה לא מוכיח.** ייתכן שמדווחים יותר כי הציוד השתפר, והמדידה הזו לא כוללת שיטפונות וסופות חורף. "
                    f"לפני 1999 אין לנו נתוני נזק מוערך. [CRS]({CRS})")

    st.subheader("מאז 1999: ההכרזות יציבות, הנזק המוערך גדל")
    a, b = st.columns(2)[::-1]
    a.plotly_chart(money_figure(m.period, m.declarations, "הכרזות בממוצע לשנה", [f"{v:.0f}" for v in m.declarations]),
                   use_container_width=True, theme=None, key="central_count")
    b.plotly_chart(money_figure(m.period, m.damage, "נזק מוערך בשנה טיפוסית (חציון)", [C.fmt_money(v) for v in m.damage]),
                   use_container_width=True, theme=None, key="central_damage")
    st.markdown(f"**התגובה הפדרלית גדלה יחד עם הנזק המוערך, ואף יותר.** בשנה טיפוסית הנזק המוערך עלה מ-{money(p0.damage)} "
                f"ל-{money(p2.damage)}, והחלק הפדרלי מ-{p0.share:.0%} ל-{p2.share:.0%}.")

    st.subheader("ומה לגבי פוליטיקה?")
    st.markdown(f"**השפעה קטנה בספירה הארצית.** בשנות בחירות לנשיאות (1974–2016) היו בממוצע 54.3 הכרזות, ובשאר השנים 52.1. "
                f"כרבע מהבקשות להכרזה נדחות, גם בשנות בחירות. [CRS]({CRS})")

    st.subheader("התשובה")
    st.markdown("""
| החלק בשאלה | התשובה | כמה זה בטוח |
|---|---|---|
| הזינוק עד 1999 | בעיקר מדיניות: סוגי הכרזה חדשים וסף שנשחק | בטוח לגבי הסוגים החדשים. על השאר יש רק עדויות |
| האם הנזק החמיר לפני 1999 | אי אפשר לדעת | אין נתוני נזק מוערך |
| מאז 1999 | ההכרזות יציבות, הנזק המוערך והמימון גדלו | מבוסס על הנתונים שלנו |
""")
    st.markdown("**מגבלה.** הנזק המוערך נמדד רק בפרויקטים ש-FEMA מימנה, ולכן הוא לא מדד עצמאי לחומרת האסון.")
