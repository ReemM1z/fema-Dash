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
FEDREG = "https://www.govinfo.gov/content/pkg/FR-2020-12-14/pdf/2020-27094.pdf"
CRS = "https://www.everycrsreport.com/files/20170828_R42702_5c578b70adb0586f36ed3817c42aef87ded9c746.pdf"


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
        rows.append((_label(a, b), s.nDeclarationsExCovid.mean(), s.real.median(), s.federalExCovid.sum() / s.damageExCovid.sum()))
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

    st.markdown(f"במבט ראשון הסיפור פשוט: בשנות ה-50 הוכרזו {first:.0f} אסונות בשנה, וסביב שנת 2000 כבר {last:.0f}. "
                f"**אבל האם אמריקה באמת נעשתה מסוכנת פי {last / first:.0f}?**")
    st.caption(f"הנתונים: 1953–2023, בלי קורונה. נתוני הנזק המוערך והמימון מ-1999, מותאמים לאינפלציה (מחירי {C.CPI_BASE_YEAR}).")

    st.subheader(f"הזינוק: מ-{first:.0f} הכרזות בשנה ל-{last:.0f}")
    st.markdown(f"**כשני שליש מהעלייה הם סוגי הכרזה שפעם לא היו קיימים.** הכרזת חירום והכרזה על סיוע בכיבוי שריפה "
                f"אחראיות ל-{new_share:.0%} ממנה. גם ההכרזות על אסון גדול עלו, מ-{dr.iloc[0]:.0f} ל-{dr.loc['1999–2007']:.0f} בשנה.")
    st.plotly_chart(types_figure(bp), use_container_width=True, theme=None, key="central_types")

    st.subheader("הכללים השתנו תוך כדי המשחק")
    st.markdown(f"ב-1970 ניתנה ההכרזה הראשונה לסיוע בכיבוי שריפה, וב-1974 נוסף סוג שלם חדש, הכרזת חירום. "
                f"ב-2009 שונתה מדיניות השלג, ובשנה שאחריה 22 אירועים שקודם היו נרשמים כחירום נרשמו כאסון גדול. [CRS]({CRS})")
    st.markdown(f"**וגם הרף ירד, בלי שאיש הוריד אותו.** כדי להכריז על אסון, הנזק צריך לעבור סכום מסוים לכל תושב במדינה. "
                f"מ-1986 עד 1999 הסכום נשאר דולר אחד ולא עודכן לאינפלציה, ולכן בכל שנה היה קל יותר לעבור אותו [Federal Register]({FEDREG}). "
                f"הפער לא נסגר: משרד מבקר המדינה האמריקאי בדק 508 הכרזות מ-2004–2011, ומצא ש-44% מהן לא היו עוברות את הרף "
                f"אילו עלה עם ההכנסה לנפש, ו-25% אילו עלה עם האינפלציה. [GAO]({GAO})")

    st.subheader("ואולי האסונות עצמם החמירו?")
    st.markdown(f"יש מה שתומך בזה: מאז 1974 עלה מספר הדיווחים על טורנדו, ברד ורוחות יחד עם ההכרזות, ואוכלוסיית ארה״ב "
                f"הוכפלה מאז 1953, כך שיש יותר מה להרוס. **אבל זו לא הוכחה.** ייתכן שפשוט מדווחים יותר כי הציוד השתפר, "
                f"והמדידה הזו לא כוללת שיטפונות וסופות חורף. ופוליטיקה? בשנות בחירות לנשיאות (1974–2016) היו בממוצע "
                f"54.3 הכרזות לעומת 52.1 בשאר השנים, הבדל קטן מכדי להסביר זינוק. [CRS]({CRS})")

    st.subheader("מאז 1999: ההכרזות יציבות, הנזק המוערך גדל")
    a, b = st.columns(2)[::-1]
    a.plotly_chart(money_figure(m.period, m.declarations, "הכרזות בממוצע לשנה", [f"{v:.0f}" for v in m.declarations]),
                   use_container_width=True, theme=None, key="central_count")
    b.plotly_chart(money_figure(m.period, m.damage, "נזק מוערך בשנה טיפוסית (חציון)", [C.fmt_money(v) for v in m.damage]),
                   use_container_width=True, theme=None, key="central_damage")
    st.markdown(f"**כאן שני הקווים נפרדים.** מספר ההכרזות אפילו ירד מעט, אבל הנזק המוערך בשנה טיפוסית עלה מ-{money(p0.damage)} "
                f"ל-{money(p2.damage)}, והחלק הפדרלי מ-{p0.share:.0%} ל-{p2.share:.0%}.")

    st.subheader("מאיפה הגיע הנזק המוערך")
    # fixed sums from pa_yearly, 1999-2007 against 2016-2023
    st.markdown("**מההוריקנים, כמעט כולו.** הנזק המוערך הכולל גדל מ-\\$85B בשנים 1999–2007 ל-\\$169B בשנים 2016–2023. "
                "מתוך תוספת של \\$84B, ההוריקנים הם \\$83B. גם בעמוד סוגי האסון רואים זאת: הם 73% מכל הנזק המוערך, "
                "ושלוש שנים בלבד, 2005, 2012 ו-2017, מרכזות 60% ממנו.")

    st.subheader("המסקנה")
    with st.container(border=True):     # plain black text in a rectangular frame, bold only on the point
        st.markdown("**מספר ההכרזות מספר על וושינגטון יותר משהוא מספר על מזג האוויר.** הזינוק הגדול הגיע כשנוספו סוגי "
                    "הכרזה חדשים והרף להכרזה נשחק. כשהמספר התייצב, הנזק המוערך דווקא המשיך לגדול, **כמעט כולו בגלל "
                    "הוריקנים.**\n\n"
                    "לכן התשובה: **יש יותר הכרזות בעיקר כי הממשל התחיל להכריז על יותר דברים, ובקלות רבה יותר.** "
                    "לא מצאנו הוכחה שזה קרה כי האסונות נעשו הרסניים יותר.")
    st.caption("לפני 1999 אין נתוני נזק מוערך, ולכן לא ניתן למדוד אם האסונות החמירו בתקופת הזינוק.")
