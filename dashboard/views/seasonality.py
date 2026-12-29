"""View 3 - seasonality (T4, T5): two charts with one column per season. Top, interactive: share of each disaster type's
declarations in the season; a click on a row opens, below, the details of that type: its months, and its
states or, for "Other", the events inside it. Bottom: damage in the season's three months. (Report 3.6: replaced the month heatmap of 3A, whose January-December
axis cut the winter in two.)"""
import math
import re
from dataclasses import replace
from functools import partial

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from dashboard.config import (AXIS, FUNDING_INCOMPLETE_FROM, GROUP_COLORS, GROUP_LABELS, INK, INK_2, MONEY_FROM, MONTHS_HE,
                              PARTIAL_YEAR, SEASON_COLORS, SURFACE, base_layout, fmt_money, style_axes)
from dashboard.data import apply_dims, monthly_damage, monthly_declaration_share, season_declarations
from dashboard.views.geography import STATE_NAMES

MONTHS_FULL = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני",
               "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
SEASONS = {"חורף": [12, 1, 2], "אביב": [3, 4, 5], "קיץ": [6, 7, 8], "סתיו": [9, 10, 11]}   # meteorological seasons
SEASON_OF = {m: s for s, months in SEASONS.items() for m in months}
ROW_PX, BAR_PX = 68, 160
MARGIN_L = 172       # the same on both charts, so a season's column sits at the same place in both
PERCENT_PX = 12      # the percentages stay quiet beside the bars
NAVY = "#1e3a5f"     # the money section's one colour; only its month and season labels take the season's colour
FADED = 0.4          # opacity of a row's bars outside its peak season, and of months outside the picked season
# rows run by peak season, so the peaks make a diagonal; the two types without a clear season are last
ROW_ORDER = ["Winter", "Flood", "Fire", "Hurricane/Tropical", "Severe Storm", "Geologic", "Biological", "Other"]
X_TITLES = ["חלק מההכרזות של אותו סוג אסון (%)", "חודש תחילת האירוע"]
SCALE_NOTE = "הגובה לפי שורש ריבועי, כדי שיראו גם את החודשים הקטנים: עמודה גבוהה פי 2 היא נזק גדול פי 4."
TITLES = ["חלק ההכרזות של כל סוג אסון בכל עונה", "סכום הנזק המוערך לפי חודש, כל השנים שנבחרו יחד"]

# "\\$": two bare dollar signs in one markdown string render as LaTeX
INTRO = ("**הנזק המוערך מתרכז בסוף הקיץ, בגלל ההוריקנים.** אסונות שהתחילו באוגוסט–אוקטובר גרמו נזק של \\$257.8B "
         "מתוך \\$318.9B.")
DATA_NOTE = "הנתונים: 1999–2023, בלי קורונה, מותאמים לאינפלציה (מחירי 2025)."
EXPLAIN_TYPES = ("**שלג וקרח בחורף, שיטפונות באביב, שריפות בקיץ.** 81% מהכרזות השלג והקרח הגיעו בדצמבר–פברואר, 47% "
                 "מהשיטפונות במרץ–מאי, ו-51% מהשריפות ביוני–אוגוסט.")
HOW_TO_READ = "**לחיצה על שורה** פותחת את הפירוט שלה בגרף שמתחת. כל שורה היא 100% מההכרזות של אותו סוג."
EXPLAIN_DAMAGE = ("**בגלל ההוריקנים.** הם אחראים ל-\\$130.2B מתוך \\$145.2B של ספטמבר, סכום כל חודשי ספטמבר ב-1999–2023. "
                  "\\$105.1B ממנו נגרמו בשנה אחת, 2017, עם מריה ואירמה. **כבו את המתג** כדי לראות את השנה בלעדיהם.")
EXPLAIN_NO_HURRICANES = ("**הפער בין החודשים כמעט נעלם.** בלי הוריקנים נשארים \\$85.5B מתוך \\$318.9B. ספטמבר עדיין "
                         "מוביל, בעיקר בגלל פיגועי 11 בספטמבר: \\$9.3B מתוך \\$15.0B. **כבו גם אותם** במתג שליד.")
EXPLAIN_NO_OUTLIERS = ("**דצמבר הוא החודש עם הכי הרבה נזק מוערך בממוצע:** כ-\\$0.4B בשנה, \\$10.1B ב-1999–2023. זה לא בגלל "
                       "אירוע אחד: גם בלי השנה הגדולה ביותר שלו, 2007, הוא נשאר ראשון.")
EXPLAIN_NO_SEPT11 = ("**בגלל ההוריקנים.** בלי פיגועי 11 בספטמבר (\\$9.3B) הם כמעט כל ספטמבר: \\$130.2B מתוך \\$135.9B.")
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


def by_season(groups):
    return sorted(groups, key=ROW_ORDER.index)


def season_share(ms):
    """monthly_declaration_share -> (share, nDeclarations), each disasterGroup x season."""
    season = ms.month.map(SEASON_OF)
    wide = ms.groupby(["disasterGroup", season])[["share", "nDeclarations"]].sum().unstack()
    groups = by_season(wide.index)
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
    """ms = monthly_declaration_share (non-empty) -> one row per type, with a small bar per season (height = share of the
    type's declarations). Each cell is covered by a clear bar, so a click anywhere on a row picks it (customdata)."""
    share, _ = season_share(ms)
    n = len(share)
    base = [n - 1 - i for i in range(n)]                   # first row on top
    fig = make_subplots(rows=1, cols=4, shared_yaxes=True, horizontal_spacing=0.02)
    for col, name in enumerate(SEASONS, 1):
        s = share[name]
        fig.add_trace(go.Bar(
            x=[0] * n, y=s * 0.7, base=base, width=0.5, showlegend=False, hoverinfo="skip",
            marker=dict(color=[GROUP_COLORS[g] for g in s.index], cornerradius=4,
                        opacity=[1 if share.loc[g].max() == v else FADED for g, v in s.items()]),
            text=[f"{v:.0%}" for v in s], textposition="outside", cliponaxis=False, constraintext="none",
            textfont=dict(color=INK_2, size=PERCENT_PX)), row=1, col=col)
        fig.add_trace(go.Bar(
            x=[0] * n, y=[0.98] * n, base=base, width=1, showlegend=False,
            marker=dict(color=["rgba(31,45,61,0.14)" if (g, name) == (group, season) else
                               "rgba(31,45,61,0.07)" if g == group else "rgba(0,0,0,0)" for g in s.index]),
            selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=1)),   # no dimming on click
            customdata=[[g, name, GROUP_LABELS[g], f"{v:.0%}"] for g, v in s.items()],
            hovertemplate=rtl(f"<b>%{{customdata[2]}}</b><br>{name}: %{{customdata[3]}} מההכרזות<br>לחיצה מציגה פירוט")
            + "<extra></extra>"), row=1, col=col)
        fig.add_annotation(text=_season_title(name), x=0.5, xref=f"x{col if col > 1 else ''} domain", y=1, yref="paper",
                           yanchor="bottom", showarrow=False, font=dict(size=15))
    _chart_title(fig, TITLES[0], 44)
    _x_title(fig, X_TITLES[0], -4)
    _finish(fig, ROW_PX * n, 78, 45, barmode="overlay")
    fig.update_xaxes(range=[-0.5, 0.5], showgrid=False, showticklabels=False, zeroline=False)
    fig.update_yaxes(range=[0, n], tickvals=[b + 0.4 for b in base], ticktext=[rtl(GROUP_LABELS[g]) for g in share.index],
                     showgrid=False, zeroline=False, ticks="", tickfont_color=INK, automargin=False)
    fig.update_yaxes(title=dict(text="סוג האסון", standoff=0), row=1, col=1)
    for b in base:                                          # the baseline of each row
        fig.add_hline(y=b, line=dict(color=AXIS, width=1))
    return fig


def damage_by_group(t, f):
    """Damage per month (rows) and disaster type (columns), largest type first; types without damage are left out."""
    wide = pd.DataFrame({g: monthly_damage(t, replace(f, groups=(g,))).set_index("month").damage for g in f.groups},
                        index=pd.RangeIndex(1, 13, name="month"))
    total = wide.sum()
    return wide[total[total > 0].sort_values(ascending=False).index]


def sept11_damage(t, f):
    """Damage of the September 11 attacks per type; FEMA files them as Fire (NY, NJ) and Other (VA)."""
    d = apply_dims(t["pa_year_month"], f)
    d = d[d.year.between(*f.years) & (d.year == 2001) & (d.month == 9) & d.disasterGroup.isin(["Fire", "Other"])]
    return d.groupby("disasterGroup").damage.sum()


# The money section is one HTML block and its switches are CSS only: Streamlit redraws a Plotly chart from scratch on
# every rerun, so the bars could not glide. State "10" = hurricanes in, 9/11 out.
STATES = ("11", "10", "01", "00")
DAMAGE_CSS = """<style>
.dmg{direction:rtl;text-align:right}.dmg h3{font-size:1.5rem;margin:.6rem 0}.dmg p{margin:0 0 1rem}
.dmg .switches{display:flex;gap:28px;margin-bottom:12px}
.dmg label{display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:600}
.dmg input{appearance:none;width:46px;height:26px;border-radius:99px;background:#cbd5e1;position:relative;cursor:pointer;margin:0;transition:background .3s}
.dmg input::after{content:"";position:absolute;width:20px;height:20px;top:3px;right:23px;border-radius:50%;background:#fff;box-shadow:0 1px 3px #0004;transition:right .3s}
.dmg input:checked{background:""" + NAVY + """}.dmg input:checked::after{right:3px}
.dmg .card{background:#fff;border-radius:10px;padding:14px 16px;margin-bottom:12px;font-size:13px}
.dmg .plot{direction:ltr;display:grid;grid-template-columns:52px repeat(4,1fr);gap:14px}
.dmg .axis,.dmg .bars{height:260px;position:relative}
.dmg .bars{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;border-bottom:1px solid #cbd5e1}
.dmg .col{display:flex;flex-direction:column-reverse;align-items:center;height:100%}
.dmg .bar{flex:none;height:var(--h);transition:height .8s cubic-bezier(.65,0,.35,1)}
.dmg .bar{width:62%;background:""" + NAVY + """;border-radius:8px 8px 0 0;position:relative}
.dmg .note{direction:rtl;color:#4d4d4d;margin:2px 0 10px}
.dmg .stack{position:relative;width:100%;height:18px}.dmg .stack span{position:absolute;inset:0;text-align:center}
.dmg .bars .stack span{text-shadow:0 0 2px #fff,0 0 2px #fff,0 0 3px #fff,0 0 4px #fff}   /* over the grid lines */
.dmg .axis{border-right:1px solid #94a3b8}
.dmg .axis span{position:absolute;right:9px;transform:translateY(50%)}
.dmg .axis span::after{content:"";position:absolute;right:-9px;top:50%;width:6px;border-top:1px solid #94a3b8}
.dmg .grid{position:absolute;inset:0}.dmg .grid i{position:absolute;left:0;right:0;border-top:1px solid #e7e7e7}
.dmg .months{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;text-align:center;padding-top:4px}
.dmg .v{opacity:0;visibility:hidden;transition:opacity .5s}
.dmg .text{display:grid}.dmg .text>.v{grid-area:1/1}
.dmg .xt{direction:rtl;text-align:center;margin-top:8px}
""" + "".join(
    f'.dmg:has(.h{"" if h == "1" else ":not"}{":checked" if h == "1" else "(:checked)"})'
    f':has(.s{":checked" if s == "1" else ":not(:checked)"}) {rule}'
    for h, s in STATES
    for rule in (f".bar{{--h:var(--s{h}{s})}}", f".v{h}{s}{{opacity:1;visibility:visible}}")) + "</style>"


def _html(markdown):
    """The few marks the page's sentences use: bold and an escaped dollar."""
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", markdown.replace("\\$", "$"))


def damage_states(wide, attacks):
    """Month x type damage per switch state."""
    out = {}
    for state in STATES:
        shown = wide.copy()
        if state[0] == "0" and "Hurricane/Tropical" in shown:
            shown["Hurricane/Tropical"] = 0.0
        if state[1] == "0":
            for group, amount in attacks.items():
                if group in shown:
                    shown.loc[9, group] -= amount
        out[state] = shown
    return out


def _variants(texts, tag="span"):
    """One element per switch state; the CSS shows the current one."""
    return "".join(f'<{tag} class="v v{state}">{texts[state]}</{tag}>' for state in STATES)


def _height(value, top):
    """Position on the square-root axis, 0 to 1. A negative sum (cancelled projects) is drawn as zero."""
    return math.sqrt(max(value, 0) / top)


def _sqrt_ticks(top, gap=0.13):
    """0 and round amounts under top, from the largest down, at least gap of the axis height apart."""
    ticks, last = [], 1 + gap
    for power in range(math.floor(math.log10(top)), -1, -1):
        for k in (5, 2, 1.5, 1):
            at = _height(k * 10 ** power, top)
            if at <= min(1, last - gap) and at >= gap:
                ticks.append(k * 10 ** power)
                last = at
    return [0, *reversed(ticks)]


def _tick_label(v):
    """$150B / $0 / $500M: like fmt_money, without a needless .0"""
    unit, size = next(((u, s) for u, s in (("B", 1e9), ("M", 1e6), ("K", 1e3)) if v >= s), ("", 1))
    return f"${v / size:g}{unit}"


def conclusion(totals, state, hurricanes, sept11):
    """One sentence per switch state, from the data, so it also holds under any sidebar filter. totals = month totals
    per state; hurricanes / sept11 = whether the filter has them at all (else their switch removes nothing)."""
    if totals[state].sum() <= 0:
        return ""
    first, now = (MONTHS_FULL[totals[s].idxmax() - 1] for s in ("11", state))
    removed = [name for name, off in (("ההוריקנים", hurricanes and state[0] == "0"),
                                      ("11 בספטמבר", sept11 and state[1] == "0")) if off]
    if not removed:
        hint = " נסו לכבות את המתגים כדי לבדוק אם זה נשאר כך." if hurricanes or sept11 else ""
        return f"**כלומר,** ממבט ראשוני {first} נראה החודש המסוכן ביותר.{hint}"
    # "without unusual events" only once everything that can be removed is off
    unusual = " ללא אירועים חריגים" if len(removed) == int(hurricanes) + int(sept11) else ""
    after = "אחרי הורדת " + " ו-".join(removed)
    if now == first:
        return f"**כלומר,** גם {after}, **{now} נשאר החודש המסוכן בשנה**{unusual}."
    return (f"**כלומר,** ממבט ראשוני {first} נראה החודש המסוכן ביותר, אך {after} רואים כי "
            f"**{now} הוא החודש המסוכן בשנה**{unusual}.")


def damage_html(states, md, years, hurricanes, sept11):
    """The money section: heading, sentence, switches, stacked bars per month and the summary sentence."""
    totals = {s: w.sum(axis=1) for s, w in states.items()}
    peak = {s: max(t.max(), 1.0) * 1.2 for s, t in totals.items()}
    money = {s: fmt_money(t[9]) for s, t in totals.items()}
    titles = {s: f"ספטמבר לבדו: {money[s]} נזק מוערך בסך הכול" for s in ("11", "10")}
    titles.update({"01": f"בלי הוריקנים ספטמבר יורד ל-{money['01']}", "00": f"בלי אירועים חריגים, {MONTHS_FULL[totals['00'].idxmax() - 1]} מוביל"})
    texts = {"11": EXPLAIN_DAMAGE, "10": EXPLAIN_NO_SEPT11, "01": EXPLAIN_NO_HURRICANES, "00": EXPLAIN_NO_OUTLIERS}
    summaries = {}
    for s, t in totals.items():
        d = md.assign(damage=t.to_numpy(), share=(t / t.sum()).fillna(0).to_numpy())
        summaries[s] = _html(damage_summary(d, years)) if t.sum() > 0 else "אחרי ההחרגה אין נזק מוערך לבחירה הזו."

    def switch(css, label, shown):    # a switch without data keeps its "on" box, hidden
        hide = "" if shown else ' style="display:none"'
        checked = "" if css == "h" and not shown else " checked"
        return f'<label{hide}><input type="checkbox" class="{css}"{checked}>{label}</label>'

    ticks, lines = {}, {}
    for s, top in peak.items():
        at = {v: f"{_height(v, top):.2%}" for v in _sqrt_ticks(top)}
        ticks[s] = "".join(f'<span style="bottom:{y}">{_tick_label(v)}</span>' for v, y in at.items())
        lines[s] = "".join(f'<i style="bottom:{y}"></i>' for v, y in at.items() if v)
    grid = "".join(f'<div class="grid v v{s}">{lines[s]}</div>' for s in STATES)
    seasons = ""
    for season, months in SEASONS.items():
        bars = ""
        for m in months:
            label = _variants({s: fmt_money(totals[s][m]) for s in STATES})
            height = ";".join(f"--s{s}:{_height(totals[s][m], peak[s]):.3%}" for s in STATES)
            bars += f'<div class="col"><div class="bar" style="{height}"></div><div class="stack">{label}</div></div>'
        names = "".join(f"<span>{MONTHS_HE[m - 1]}</span>" for m in months)
        total = _variants({s: f"{season}: {fmt_money(totals[s][months].sum())}" for s in STATES})
        seasons += (f'<div><div class="bars">{grid}{bars}</div><div class="months" style="color:{SEASON_COLORS[season]}">{names}</div>'
                    f'<div class="stack text" style="color:{SEASON_COLORS[season]};font-weight:600" dir="rtl">{total}</div></div>')
    axis = "".join(f'<div class="v v{s}">{ticks[s]}</div>' for s in STATES)
    return (DAMAGE_CSS + '<div class="dmg">'
            f'<div class="text">{_variants({s: f"<h3>{titles[s]}</h3><p>{_html(texts[s])}</p>" for s in STATES}, "div")}</div>'
            f'<div class="text">{_variants({s: _html(conclusion(totals, s, hurricanes, sept11)) for s in STATES}, "p")}</div>'
            f'<div class="switches">{switch("h", "כולל הוריקנים", hurricanes)}{switch("s", "כולל 11 בספטמבר", sept11)}</div>'
            f'<div class="card"><strong>{TITLES[1]}</strong><div class="note">{SCALE_NOTE}</div>'
            f'<div class="plot"><div class="axis">{axis}</div>{seasons}</div><div class="xt">{X_TITLES[1]}</div></div>'
            f'<div class="text">{_variants(summaries, "p")}</div></div>')


def _render_damage(t, f, md):
    wide = damage_by_group(t, f)
    attacks = sept11_damage(t, f)
    st.html(damage_html(damage_states(wide, attacks), md, f.years, "Hurricane/Tropical" in wide, attacks.sum() > 0))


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
    examples = " או ".join(kinds.index[:2])
    return (f"**\"אחר\" הוא לא עונה.** רק {kinds.sum():,} מתוך {len(d):,} ההכרזות, אירועים שונים כמו {examples}, "
            "ולכן אין בו דפוס עונתי.")


def detail_figure(d, group, season=None):
    """Right: the type's declarations per month, winter first, the picked season in full colour. Left: breakdown().
    Both are shares, as in season_figure."""
    months = [m for ms in SEASONS.values() for m in ms]
    count = d[d.disasterGroup == group].month.value_counts().reindex(months, fill_value=0)
    month_share = count / max(count.sum(), 1)
    parts = breakdown(d, group, season, n=5)[::-1]            # largest on top
    picked = d[(d.disasterGroup == group) & (d.month.map(SEASON_OF).eq(season) | (season is None))]
    part_share = parts / max(len(picked), 1)
    color = GROUP_COLORS[group]
    fig = make_subplots(rows=1, cols=2, column_widths=[0.36, 0.64], horizontal_spacing=0.08)
    fig.add_trace(go.Bar(x=part_share.to_numpy(), y=[rtl(k) for k in parts.index], orientation="h", width=0.6,
                         showlegend=False, marker=dict(color=color, cornerradius=4), text=[f"{v:.0%}" for v in part_share],
                         textposition="outside", cliponaxis=False, constraintext="none",
                         textfont=dict(color=INK_2, size=PERCENT_PX), hoverinfo="skip"), row=1, col=1)
    fig.add_trace(go.Bar(x=list(range(12)), y=month_share.to_numpy(), width=0.7, showlegend=False, textposition="outside",
                         marker=dict(color=color, cornerradius=4,
                                     opacity=[1 if season in (None, SEASON_OF[m]) else FADED for m in months]),
                         text=[f"{v:.0%}" if v >= 0.05 else "" for v in month_share], cliponaxis=False,
                         constraintext="none", textfont=dict(color=INK_2, size=PERCENT_PX), hoverinfo="skip"), row=1, col=2)
    where = "אילו אירועים" if group == "Other" else "המדינות המובילות"
    titles = (where + (f" · {season}" if season else ""), "באיזה חודש")
    for i, title in enumerate(titles):
        fig.add_annotation(text=rtl(title), showarrow=False, font=dict(size=14, color=INK), x=1, xanchor="right", y=1,
                           xref=f"x{i + 1 if i else ''} domain", yref="paper", yanchor="bottom", yshift=8)
    fig.update_layout(base_layout(height=max(28 * len(parts), 140) + 85, dragmode=False,
                                  margin=dict(l=10, r=10, t=35, b=50)))
    style_axes(fig)
    fig.update_xaxes(range=[0, max(part_share.max(), 0.01) * 1.25] if len(parts) else [0, 1], showgrid=False,
                     showticklabels=False, row=1, col=1, title_text="חלק מההכרזות")
    fig.update_yaxes(showgrid=False, ticks="", tickfont_color=INK, row=1, col=1)
    fig.update_xaxes(showgrid=False, tickvals=list(range(12)), row=1, col=2, title_text="חודש", ticktext=[
        f"<span style='color:{SEASON_COLORS[SEASON_OF[m]]}'>{MONTHS_HE[m - 1]}</span>" for m in months])
    fig.update_yaxes(range=[0, max(month_share.max(), 0.01) * 1.2], showticklabels=False, showgrid=False,
                     title_text="חלק מההכרזות", row=1, col=2)
    return fig


def _pick_from_click(key):
    """A click on a row picks its type and the season of the cell; a second click on that cell goes back to the whole
    year. The chart gets a new key, so no stale Plotly selection is left (as in view 4)."""
    points = st.session_state[key]["selection"].get("points", [])
    cell = next((p["customdata"] for p in points if p.get("customdata")), None)
    if cell:
        group, season = cell[0], cell[1]
        same = (group, season) == (st.session_state.get("season_type"), st.session_state.get("season_name"))
        st.session_state["season_type"], st.session_state["season_name"] = group, None if same else season
    st.session_state["season_click"] = st.session_state.get("season_click", 0) + 1


def _render_details(d, group, season):
    by = d[d.disasterGroup == group].month.map(SEASON_OF).value_counts(normalize=True)
    shown = season or by.idxmax()                  # whole year: name the peak season
    st.markdown(f"**{GROUP_LABELS[group]}:** {by.get(shown, 0):.0%} מההכרזות ב{shown}.")
    st.plotly_chart(detail_figure(d, group, season), use_container_width=True, theme=None, key="season_detail_chart")


def damage_summary(md, years):
    """T5 in one sentence: the (up to) 3 months with the most damage and how much they hold together."""
    top = md[md.share > 0].nlargest(3, "share")
    names = [f"ב{MONTHS_FULL[m - 1]}" for m in top.month]
    months = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " ו" + names[-1]
    first = max(years[0], MONEY_FROM)   # money before MONEY_FROM is a few % coverage, so the sentence starts there
    period = f"בשנים {first}–{years[1]}" if first != years[1] else f"בשנת {first}"
    money = lambda v: fmt_money(v).replace("$", "\\$")
    alone = f"; {MONTHS_FULL[top.month.iloc[0] - 1]} לבדו: {money(top.damage.iloc[0])}" if len(names) > 1 else ""
    return f"**{money(top.damage.sum())} נזק מוערך** בסך הכול {period} נגרם באסונות שהתחילו {months}{alone}."


def render(t, f):
    st.markdown(INTRO)
    st.markdown(DATA_NOTE)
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

    if has_money:
        _render_damage(t, f, md)

    st.subheader("לכל סוג אסון יש עונה משלו")
    st.markdown(EXPLAIN_TYPES)
    st.markdown(HOW_TO_READ)
    d = season_declarations(t, f)
    groups = by_season(set(d.disasterGroup))
    if st.session_state.get("season_type") not in groups:      # first visit, or the filter hides the picked type
        st.session_state["season_type"] = "Winter" if "Winter" in groups else groups[0]
        st.session_state["season_name"] = None
    group, season = st.session_state["season_type"], st.session_state.get("season_name")
    key = f"season_chart_{st.session_state.get('season_click', 0)}"
    st.plotly_chart(season_figure(ms, group, season), use_container_width=True, theme=None, key=key,
                    on_select=partial(_pick_from_click, key), selection_mode="points")
    _render_details(d, group, season)
    if group == "Other":
        st.markdown(other_summary(d))
