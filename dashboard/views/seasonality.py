"""View 3 - seasonality (T4, T5): two charts with one column per season. Top, interactive: share of each disaster type's
declarations in the season; a click on a bar (or the box above it) opens the details of that type: its months, and its
states or, for "Other", the events inside it. Bottom: damage in the season's three months. (Report 3.6: replaced the month heatmap of 3A, whose January-December
axis cut the winter in two.)"""
from functools import partial

import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from dashboard.config import (AXIS, FUNDING_INCOMPLETE_FROM, GROUP_COLORS, GROUP_LABELS, INK, INK_2, MONEY_FROM, MONTHS_HE,
                              PARTIAL_YEAR, SEASON_COLORS, SURFACE, TREND_DAMAGE, base_layout, finding, fmt_money, style_axes)
from dashboard.data import monthly_damage, monthly_declaration_share, season_declarations
from dashboard.views.geography import STATE_NAMES

MONTHS_FULL = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני",
               "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
SEASONS = {"חורף": [12, 1, 2], "אביב": [3, 4, 5], "קיץ": [6, 7, 8], "סתיו": [9, 10, 11]}   # meteorological seasons
SEASON_OF = {m: s for s, months in SEASONS.items() for m in months}
ROW_PX, BAR_PX = 38, 160
MARGIN_L = 172       # the same on both charts, so a season's column sits at the same place in both
PERCENT_PX = 12      # the percentages stay quiet beside the bars
FADED = 0.25         # opacity of the bars that are not picked
X_TITLES = ["חלק מההכרזות של אותו סוג אסון (%)", "חודש תחילת האירוע"]
TITLES = ["חלק ההכרזות של כל סוג אסון בכל עונה", "חלק מהנזק המוערך לפי חודש"]

EXPLAIN_TYPES = ("כל שורה היא סוג אסון, והיא מתחלקת בין ארבע העונות (סך השורה 100%) לפי חודש תחילת האירוע. "
                 "**לחיצה על עמודה פותחת פירוט** של סוג האסון באותה עונה; לחיצה נוספת סוגרת אותו.")
EXPLAIN_DAMAGE = ("**למה ספטמבר?** זה שיא עונת ההוריקנים: 90% מהנזק של ספטמבר הוא מהוריקנים, ו-72% ממנו משנה אחת, 2017, "
                  "שבה פגעו מריה ואירמה. זה מתחבר לגרף העליון: 96% מהכרזות ההוריקנים הן בקיץ ובסתיו. "
                  "גם אוגוסט ואוקטובר בולטים בגלל הוריקן אחד בכל חודש: קתרינה (2005) וסנדי (2012). המספרים בפסקה הם ל-1999–2023 ולא משתנים עם המסננים.")
# Words in FEMA's titles of "Other" declarations -> the kind of event. The first match wins.
OTHER_KINDS = [
    (("SARGASSUM", "WATER CRISIS", "WATER MAIN", "SEAWATER", "CONTAMINATED WATER", "WATER CONTAMINATION", "LEAD AND COPPER",
      "SEWER LINE"), "משבר מים"),
    (("CHEMICAL", "TOXIC WASTE", "CHLORINE", "METHANE"), "דליפה כימית"),
    (("EXPLOSION",), "פיצוץ או טרור"),
    (("DROUGHT", "WATER SHORTAGE", "FIRE HAZARD"), "בצורת"),
    (("POWER",), "הפסקת חשמל"),
    (("SPACE SHUTTLE",), "אסון המעבורת קולומביה"),
    (("INAUGURATION",), "השבעת נשיא"),
    (("COLLAPSE",), "קריסת מבנה או גשר"),
    (("WEST NILE",), "נגיף הנילוס המערבי"),
    (("WIND", "TIDAL", "SEISMIC", "TYPHOON", "SEVERE WEATHER"), "רוח או גלים"),
    (("ALGAE", "EL NINO"), "פגיעה בדיג"),
]


def rtl(text):
    """Wrap each line in RLE..PDF: Plotly's SVG text is LTR, which scrambles Hebrew next to $1.2B, % or ()."""
    return "<br>".join(f"‫{line}‬" for line in text.split("<br>"))


def by_name(groups):
    """The groups by their Hebrew name; "Other" is a mix of rare types, so it is always last."""
    return sorted(groups, key=lambda g: (g == "Other", GROUP_LABELS[g]))


def season_share(ms):
    """monthly_declaration_share -> (share, nDeclarations), each disasterGroup x season."""
    season = ms.month.map(SEASON_OF)
    wide = ms.groupby(["disasterGroup", season])[["share", "nDeclarations"]].sum().unstack()
    groups = by_name(wide.index)
    return wide.share.loc[groups, list(SEASONS)], wide.nDeclarations.loc[groups, list(SEASONS)]


def _season_title(season):
    """A season's name and months in its colour, above its column."""
    months = SEASONS[season]
    return (f"<span style='color:{SEASON_COLORS[season]}'>" + rtl(f"<b>{season}</b>") + "<br>"
            + rtl(f"{MONTHS_HE[months[0] - 1]}–{MONTHS_HE[months[-1] - 1]}") + "</span>")


def _chart_title(fig, text, yshift):
    fig.add_annotation(text=rtl(text), showarrow=False, font=dict(size=15, color=INK), x=1, xref="paper", xanchor="right",
                       y=1, yref="paper", yanchor="bottom", yshift=yshift)


def _x_title(fig, text, yshift):
    """One x title for the four columns."""
    fig.add_annotation(text=rtl(text), showarrow=False, font=dict(size=15, color=INK), x=0.5, xref="paper",
                       y=0, yref="paper", yanchor="top", yshift=yshift)


def _finish(fig, height, top, bottom, **layout):
    fig.update_layout(base_layout(height=height + top + bottom, dragmode=False,
                                  margin=dict(l=MARGIN_L, r=10, t=top, b=bottom), **layout))
    fig.update_layout(hoverlabel=dict(bgcolor=SURFACE, bordercolor=AXIS, font_color=INK, align="right"))
    return style_axes(fig)


def season_figure(ms, group=None, season=None):
    """ms = monthly_declaration_share (non-empty) -> bars per type in four season columns, types by name. A click on a
    bar picks its type and season (customdata[2:]); the picked bars keep their colour and the others fade."""
    share, count = season_share(ms)
    total = count.sum(axis=1)
    fig = make_subplots(rows=1, cols=4, shared_yaxes=True, horizontal_spacing=0.02)
    for col, name in enumerate(SEASONS, 1):
        s = share[name]
        picked = [group is None or (g == group and season in (None, name)) for g in s.index]
        fig.add_trace(go.Bar(
            x=s, y=[rtl(GROUP_LABELS[g]) for g in s.index], orientation="h", width=0.6, showlegend=False,
            marker=dict(color=[GROUP_COLORS[g] for g in s.index], cornerradius=4, opacity=[1 if p else FADED for p in picked]),
            selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=1)),   # the fading does the emphasis
            text=[f"{v:.0%}" for v in s],
            textposition="outside", cliponaxis=False, constraintext="none", textfont=dict(color=INK_2, size=PERCENT_PX),
            customdata=list(zip(count[name], total, s.index, [name] * len(s))),
            hovertemplate=rtl(f"<b>%{{y}}</b><br>עונה: {name}<br>חלק מההכרזות של הסוג: %{{x:.1%}}"
                              "<br>הכרזות בעונה: %{customdata[0]:,} מתוך %{customdata[1]:,}<br>לחיצה מציגה פירוט")
            + "<extra></extra>"), row=1, col=col)
        fig.add_annotation(text=_season_title(name), x=0.5, xref=f"x{col if col > 1 else ''} domain", y=1, yref="paper",
                           yanchor="bottom", showarrow=False, font=dict(size=15))
    _chart_title(fig, TITLES[0], 48)
    _x_title(fig, X_TITLES[0], -6)
    _finish(fig, ROW_PX * len(share), 82, 45)
    fig.update_xaxes(range=[0, share.max(axis=None) * 1.25], showgrid=False, showticklabels=False)   # room for the labels
    fig.update_yaxes(autorange="reversed", showgrid=False, showline=True, ticks="", tickfont_color=INK, automargin=False)
    fig.update_yaxes(title=dict(text="סוג האסון", standoff=0), row=1, col=1)
    return fig


def damage_figure(md):
    """md = monthly_damage -> the damage of each season's three months, all in the colour that damage has on view 1. The
    months carry their season's colour, as in season_figure above."""
    fig = make_subplots(rows=1, cols=4, shared_yaxes=True, horizontal_spacing=0.02)
    for col, (season, months) in enumerate(SEASONS.items(), 1):
        d = md.set_index("month").loc[months]
        fig.add_trace(go.Bar(
            x=[MONTHS_HE[m - 1] for m in months], y=d.share, width=0.5, showlegend=False,
            marker=dict(color=TREND_DAMAGE, cornerradius=4), text=[f"{v:.0%}" for v in d.share],
            textposition="outside", cliponaxis=False, constraintext="none", textfont=dict(color=INK_2, size=PERCENT_PX),
            customdata=[fmt_money(v) for v in d.damage],
            hovertemplate=rtl("<b>%{x}</b><br>חלק מהנזק המוערך: %{y:.1%}<br>נזק מוערך: %{customdata}") + "<extra></extra>"),
            row=1, col=col)
        fig.update_xaxes(title=dict(text=rtl(f"{season}: {d.share.sum():.0%} מהנזק המוערך"),
                                    font=dict(size=13, color=SEASON_COLORS[season])), row=1, col=col)
    _chart_title(fig, TITLES[1], 14)
    _x_title(fig, X_TITLES[1], -52)
    _finish(fig, BAR_PX, 45, 82)
    for col, season in enumerate(SEASONS, 1):
        fig.update_xaxes(showline=True, showgrid=False, ticks="", tickfont_color=SEASON_COLORS[season], row=1, col=col)
    fig.update_yaxes(tickformat=".0%", nticks=4, range=[min(0, md.share.min()), md.share.max() * 1.2], automargin=False)
    fig.update_yaxes(title_text="חלק מהנזק המוערך", row=1, col=1)
    return fig


# ---------- details of one type ----------

def other_kind(title):
    """The Hebrew kind of an "Other" declaration, from FEMA's title."""
    return next((kind for words, kind in OTHER_KINDS if any(w in title for w in words)), "שונות")


def breakdown(d, group, season=None, n=6):
    """What the declarations of one type (in one season) are made of, largest first: the kinds of event inside "Other",
    else the states with the most declarations."""
    d = d[(d.disasterGroup == group) & (d.month.map(SEASON_OF).eq(season) | (season is None))]
    names = d.declarationTitle.map(other_kind) if group == "Other" else d.state.map(lambda s: STATE_NAMES.get(s, s))
    counts = names.value_counts()
    return counts if group == "Other" else counts.head(n)


def other_summary(d):
    """What "Other" is, in one sentence, or "" when the filter has none."""
    kinds = breakdown(d, "Other")
    if kinds.empty:
        return ""
    listed = ", ".join(f"{kind} ({n})" for kind, n in kinds.items())
    return (f"**מה זה \"אחר\"?** רק {kinds.sum():,} מתוך {len(d):,} ההכרזות: {listed}. זה אוסף של אירועים מסוגים שונים, "
            "ולכן החלוקה של \"אחר\" לעונות היא לא דפוס עונתי.")


def detail_figure(d, group, season=None):
    """Right: the type's declarations per month, winter first, the picked season in full colour. Left: breakdown()."""
    months = [m for ms in SEASONS.values() for m in ms]
    count = d[d.disasterGroup == group].month.value_counts().reindex(months, fill_value=0)
    parts = breakdown(d, group, season)[::-1]                 # largest on top
    fig = make_subplots(rows=1, cols=2, column_widths=[0.36, 0.64], horizontal_spacing=0.08)
    color = GROUP_COLORS[group]
    fig.add_trace(go.Bar(x=parts.to_numpy(), y=[rtl(k) for k in parts.index], orientation="h", width=0.6, showlegend=False,
                         marker=dict(color=color, cornerradius=4), text=[f"{v:,}" for v in parts], textposition="outside",
                         cliponaxis=False, constraintext="none", textfont=dict(color=INK), hoverinfo="skip"), row=1, col=1)
    fig.add_trace(go.Bar(x=list(range(12)), y=count.to_numpy(), width=0.6, showlegend=False, textposition="outside",
                         marker=dict(color=color, cornerradius=4,
                                     opacity=[1 if season in (None, SEASON_OF[m]) else FADED for m in months]),
                         text=[f"{v:,}" for v in count], cliponaxis=False, constraintext="none", textfont=dict(color=INK),
                         hoverinfo="skip"), row=1, col=2)
    titles = ("אילו אירועים" if group == "Other" else "המדינות עם הכי הרבה הכרזות", "הכרזות לפי חודש תחילת האירוע")
    for i, title in enumerate(titles):
        fig.add_annotation(text=rtl(title), showarrow=False, font=dict(size=15, color=INK), x=1, xanchor="right", y=1,
                           xref=f"x{i + 1 if i else ''} domain", yref="paper", yanchor="bottom", yshift=14)
    fig.update_layout(base_layout(height=max(34 * len(parts), 170) + 95, dragmode=False, margin=dict(l=10, r=10, t=45, b=50)))
    style_axes(fig)
    fig.update_xaxes(range=[0, max(parts.max(), 1) * 1.2], showgrid=False, showticklabels=False, row=1, col=1,
                     title_text="מספר ההכרזות")
    fig.update_yaxes(showgrid=False, ticks="", tickfont_color=INK, row=1, col=1)
    fig.update_xaxes(showgrid=False, tickvals=list(range(12)), row=1, col=2, title_text="חודש", ticktext=[
        f"<span style='color:{SEASON_COLORS[SEASON_OF[m]]}'>{MONTHS_HE[m - 1]}</span>" for m in months])
    fig.update_yaxes(range=[0, max(count.max(), 1) * 1.2], nticks=4, title_text="מספר ההכרזות", row=1, col=2)
    return fig


def _pick_from_click(key):
    """A click on a bar picks its type and season; a click on the picked bar clears the pick. The chart gets a new key, so
    no stale Plotly selection is left (as in view 4)."""
    points = st.session_state[key]["selection"].get("points", [])
    if points and points[0].get("customdata"):
        picked = tuple(points[0]["customdata"][2:4])
        same = picked == (st.session_state.get("season_type"), st.session_state.get("season_name"))
        st.session_state["season_type"], st.session_state["season_name"] = (None, None) if same else picked
    st.session_state["season_click"] = st.session_state.get("season_click", 0) + 1


def _clear_season():
    """on_change of the type box: a type chosen there is shown for the whole year."""
    st.session_state["season_name"] = None


def _render_details(d, group, season):
    of_type = d[d.disasterGroup == group]
    n = int(of_type.month.map(SEASON_OF).eq(season).sum()) if season else len(of_type)
    text = f"**{GROUP_LABELS[group]}, {season}:** {n:,} הכרזות, {n / len(of_type):.0%} מתוך {len(of_type):,}." if season else (
        f"**{GROUP_LABELS[group]}, כל השנה:** {n:,} הכרזות.")
    st.markdown(text)
    if n:
        st.plotly_chart(detail_figure(d, group, season), use_container_width=True, theme=None, key="season_detail_chart")


def damage_summary(md, years):
    """T5 in one sentence: the (up to) 3 months with the most damage and the share they hold together."""
    top = md[md.share > 0].nlargest(3, "share")
    names = [f"ב{MONTHS_FULL[m - 1]}" for m in top.month]
    months = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " ו" + names[-1]
    first = max(years[0], MONEY_FROM)   # money before MONEY_FROM is a few % coverage, so the sentence starts there
    period = f"בשנים {first}–{years[1]}" if first != years[1] else f"בשנת {first}"
    alone = f"; {MONTHS_FULL[top.month.iloc[0] - 1]} לבדו: {top.share.iloc[0]:.0%}" if len(names) > 1 else ""
    return f"**{top.share.sum():.0%} מהנזק המוערך** {period} נגרם באסונות שהתחילו {months}{alone}."


def render(t, f):
    st.markdown(finding("seasonality"))
    ms = monthly_declaration_share(t, f)
    if ms.empty:
        st.info("אין הכרזות שמתאימות למסננים שנבחרו. שנו את המסננים בסרגל הצד.")
        return
    md = monthly_damage(t, f)
    has_money = f.years[1] >= MONEY_FROM and md.damage.sum() > 0
    if not has_money:
        st.info(f"נתוני הנזק המוערך מתחילים ב-{MONEY_FROM}, ולכן מוצגות רק ההכרזות. כדי לראות גם את הנזק המוערך, "
                f"בחרו טווח שמגיע לפחות עד {MONEY_FROM}." if f.years[1] < MONEY_FROM else
                "אין נתוני נזק מוערך לבחירה הזו (להכרזות FM אין כספי PA), ולכן מוצגות רק ההכרזות.")
    notes = []
    if "Biological" in set(ms.disasterGroup):
        notes.append("הקורונה רשומה כאירוע של ינואר 2020, ולכן היא כולה בחורף.")
    if has_money and f.years[0] < MONEY_FROM:
        notes.append(f"עמודות הנזק המוערך מתחילות ב-{MONEY_FROM}.")
    if has_money and f.years[1] >= FUNDING_INCOMPLETE_FROM:
        notes.append(f"אסונות מ-{FUNDING_INCOMPLETE_FROM} עדיין מקבלים מימון.")
    if f.years[1] == PARTIAL_YEAR:
        notes.append(f"{PARTIAL_YEAR} היא שנה חלקית.")
    if notes:
        st.caption(" ".join(notes))

    st.subheader("מתי בשנה פוגע כל סוג אסון?")
    st.markdown(EXPLAIN_TYPES)
    d = season_declarations(t, f)
    groups = by_name(set(d.disasterGroup))
    if st.session_state.get("season_type") not in groups:      # nothing picked yet, or the filter hides the picked type
        st.session_state["season_type"] = st.session_state["season_name"] = None
    group = st.selectbox("פירוט של סוג אסון", groups, index=None, key="season_type", format_func=GROUP_LABELS.get,
                         placeholder="לחצו על עמודה בגרף, או בחרו כאן", on_change=_clear_season)
    season = st.session_state.get("season_name")
    key = f"season_chart_{st.session_state.get('season_click', 0)}"
    st.plotly_chart(season_figure(ms, group, season), use_container_width=True, theme=None, key=key,
                    on_select=partial(_pick_from_click, key), selection_mode="points")
    if group:
        _render_details(d, group, season)
    st.markdown(other_summary(d))

    if has_money:
        st.subheader("באיזה חודש נגרם הנזק המוערך?")
        st.markdown(EXPLAIN_DAMAGE)
        st.plotly_chart(damage_figure(md), use_container_width=True, theme=None, key="month_damage_chart")
        st.markdown(damage_summary(md, f.years))

