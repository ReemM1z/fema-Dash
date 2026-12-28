"""View 2 (T2): which disaster types drive the jumps in damage? A year x disaster-type matrix of circles,
sized by damage (report 3.6: replaced the stacked bars of 2A, which repeated view 1). Under it a treemap of the same damage:
disaster type > state > year, opened by clicks.

Plotly text is LTR: a line that mixes Hebrew with "$1.2B" puts the money first (it then reads right-to-left
as "label $1.2B"); lines with plain numbers or % put the Hebrew first.
"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.config import (AXIS, EVENTS, FUNDING_INCOMPLETE_FROM, GROUP_COLORS, GROUP_LABELS, GROUP_ORDER, GROUP_SHORT, INK,
                              INK_2, MONEY_FROM, PARTIAL_YEAR, STATE_HE, SURFACE, base_layout, finding, fmt_money, style_axes)
from dashboard.data import big_damage, damage_by_group_state_year, damage_by_year_group

MODES = ["סכום ($)", "אחוז מהנזק השנתי המוערך"]
INCOMPLETE_OPACITY = 0.4   # years from FUNDING_INCOMPLETE_FROM on: their color at this opacity over white
LABEL_PX = 40                # the two label lines over a circle
MAX_D, MAX_D_SHARE = 46, 34  # largest circle; shares are often large in neighbouring years, so about one column wide
POWER, POWER_SHARE = 0.3, 0.5  # diameter = value ** power. 0.5 = true area, but damage spans $2M-$110B, which would
#                              draw half of the circles at MIN_D; 0.3 separates them and keeps the jumps
MIN_D = 3                    # smaller circles would be invisible
ROW_PX = MAX_D + LABEL_PX + 2  # a label fits between two largest circles, one above the other
KEY_PX, KEY_GAP_PX = 70, 24  # strip above the rows: the size key, then room for the top row's labels
MARGIN_T, MARGIN_B = 10, 60
# Zoom in, zoom out and back to the full view, always in sight. No wheel zoom: this chart fills the window, so the wheel would
# trap the reader on the way down to the treemap.
ZOOM_BUTTONS = {"displayModeBar": True, "modeBarButtonsToRemove": ["toImage", "zoom2d", "pan2d", "autoScale2d"]}

EXPLANATION = ("כל שורה היא סוג אסון וכל עמודה היא שנה, וגודל העיגול הוא הנזק המוערך. עיגול גדול הוא קפיצה: העמודה "
               "אומרת מתי, והשורה אומרת איזה סוג אסון אחראי. **השורות ממוינות לפי גודל הנזק, מהגדול לקטן,** ו\"אחר\" תמיד "
               "אחרון. מעבר עם העכבר על עיגול גדול מראה איזה אסון גרם לו.  \n**זום:** גוררים מלבן על התרשים כדי להתקרב. "
               "כדי להתרחק לוחצים על − שמעל התרשים, ולחיצה כפולה מחזירה מיד לתצוגה המלאה.")

TREEMAP_HEIGHT, PATHBAR_PX, HEADER_PX = 620, 28, 26
TILES_PX = TREEMAP_HEIGHT - PATHBAR_PX - HEADER_PX - 16     # height left for the rectangles; 16 = the margins
MIN_TYPE_AREA = 0.04         # a type gets at least this share of the treemap, so that the small ones can be seen and clicked
TWO_LINES_PX, ONE_LINE_PX = (50, 38), (130, 21)   # room for a type's name and sum at the smallest font (11px)
TREEMAP_WIDTHS = range(713, 1042, 20)              # of the drawing, in windows of 1250 to 1728 px
RATIOS = (1, 1.25, 1.5, 2, 3, 4, 6, 10, 20)
SMALL_STATE = 0.02           # states under this share of their type's damage are grouped
EXPLAIN_TREEMAP = ("כל מלבן הוא סוג אסון, וככל שהוא גדול יותר הנזק המוערך גדול יותר. **לחיצה על סוג אסון פותחת את המדינות שלו, "
                   "ולחיצה על מדינה פותחת את השנים.** כדי לחזור, לוחצים על השורה שמעל המלבנים. מעבר עם העכבר על שנה מראה אילו "
                   "אסונות היו בה. סוגי האסון והמדינות מסודרים לפי הא״ב, והשנים מהמוקדמת למאוחרת.")


def rtl(text):
    """RTL embedding (RLE..PDF): keeps a line that mixes Hebrew with numbers or % in reading order."""
    return f"\u202b{text}\u202c"


def event_of(year, group, damage, big):
    """The event behind a circle, or None: only circles from big (the size of Fire 2001) up are explained."""
    return EVENTS.get((year, group)) if damage >= big else None


def event_lines(event):
    """The event as extra tooltip lines."""
    if event is None:
        return ""
    where = "<br>" + rtl(f"{event.share} מהנזק: {event.where}") if event.where else ""
    return "<br><br><b>" + rtl(f"מה קרה: {event.what}") + "</b>" + where


def pct(x):
    return "<1%" if 0 < x < 0.005 else f"{x:.0%}"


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


def rows_by_damage(df):
    """The shown groups, most to least total damage; "Other" is a mix of rare types, so it is always last."""
    total = df.groupby("disasterGroup").damage.sum()
    return sorted((g for g in GROUP_ORDER if g in total.index), key=lambda g: (g == "Other", -total[g]))


def damage_figure(df, percent=False, big=float("inf")):
    """Year x disaster-group matrix (rows_by_damage top-down); circle size = damage, or with percent=True the group's
    share of its year, with a size key above. Years from FUNDING_INCOMPLETE_FROM on are tinted; peak_cells get direct labels.
    Circles with damage >= big name the event that caused them, in the tooltip."""
    df = with_shares(df)
    years = sorted(df.year.unique())
    groups = rows_by_damage(df)
    note = df.year.map(year_note)
    top = 1 if percent else df.damage.max()
    df = df.assign(damage_txt=df.damage.map(fmt_money),
                   share_txt=df.share.map(pct), total_txt=df.total.map(fmt_money),
                   note=np.where(note != "", "<br>" + note, ""), label="")
    events = [event_of(r.year, r.disasterGroup, r.damage, big) for r in df.itertuples()]
    df["event"] = [event_lines(e) for e in events]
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
            text=d.label, textposition="top center", textfont=dict(size=14, color=INK), cliponaxis=False,
            customdata=d[["damage_txt", "share_txt", "total_txt", "note", "event"]].to_numpy(),
            hovertemplate=("%{x} · " + GROUP_LABELS[g] + "<br><b>%{customdata[0]}</b> נזק מוערך"
                           "<br>חלק מהנזק השנתי המוערך: %{customdata[1]}<br>%{customdata[2]} נזק מוערך כולל בשנה"
                           "%{customdata[3]}%{customdata[4]}<extra></extra>"),
            hoverlabel=dict(align="right"))
    values, texts = size_key(top, percent)
    fig.add_scatter(
        x=[0.88 - 0.15 * i for i in range(len(values))], y=[0] * len(values), xaxis="x2", yaxis="y2", uid="size key",
        mode="markers+text", text=texts, textposition="middle right", textfont=dict(size=14, color=INK_2),
        marker=dict(size=[diameter(v, top, percent) for v in values], opacity=1, color=AXIS, line_width=0),
        hoverinfo="skip", cliponaxis=False)
    fig.add_annotation(x=1, xref="paper", xanchor="right", y=1, yref="paper", yanchor="top", showarrow=False,
                       text="מקרא: חלק מהנזק השנתי המוערך" if percent else "מקרא: הנזק המוערך לפי גודל העיגול",
                       font=dict(size=15, color=INK))
    if years and years[-1] >= FUNDING_INCOMPLETE_FROM:  # tinted years always sit at the right end
        first = max(years[0], FUNDING_INCOMPLETE_FROM)
        span = str(first) if first == years[-1] else f"{first}-{years[-1]}"
        fig.add_annotation(x=years[-1] + 0.5, xanchor="right", y=0, yref="paper", yanchor="top", yshift=-24,
                           text=f"מימון חלקי: {span}", showarrow=False, font=dict(size=13, color=INK_2))

    paper = ROW_PX * len(groups) + KEY_GAP_PX + KEY_PX
    fig.update_layout(base_layout(height=paper + MARGIN_T + MARGIN_B, showlegend=False,
                                  margin=dict(l=10, r=10, t=MARGIN_T, b=MARGIN_B), hovermode="closest",
                                  uirevision="damage_types", modebar=dict(color=INK_2, activecolor=INK)))
    style_axes(fig)
    fig.update_layout(
        yaxis=dict(type="category", categoryorder="array", categoryarray=[GROUP_LABELS[g] for g in groups],
                   range=[len(groups) - 0.5, -0.5], minallowed=-0.5, maxallowed=len(groups) - 0.5, tickfont_color=INK, ticks="", title="סוג האסון (ממוין לפי גודל הנזק)",
                   domain=[0, ROW_PX * len(groups) / paper]),
        xaxis=dict(dtick=1 if len(years) <= 15 else 2, showgrid=False, title="שנת ההכרזה",
                   range=[years[0] - 0.7, years[-1] + 0.7], minallowed=years[0] - 0.7, maxallowed=years[-1] + 0.7),
        # the key's circles are centred in the strip below its 20px title
        yaxis2=dict(domain=[1 - KEY_PX / paper, 1 - 20 / paper], range=[-1, 1], visible=False, fixedrange=True),
        xaxis2=dict(anchor="y2", range=[0, 1], visible=False, fixedrange=True))
    return fig


# ---------- the treemap ----------

def type_areas(share, floor=MIN_TYPE_AREA):
    """share of the damage per type (adds up to 1) -> share of the area: at least floor each, the others keep their ratios."""
    small = share.index[:0]
    while True:
        rest = share.drop(small)
        area = (rest * (1 - floor * len(small)) / rest.sum()).reindex(share.index, fill_value=floor)
        if (area >= floor).all():
            return area
        small = share.index[area <= floor]


def squarify(values, width, height, ratio=1):
    """(width, height) in px of every rectangle, in the given order: the layout that Plotly's "squarify" (from d3) will draw."""
    sizes, rest, i = [], sum(values), 0
    while i < len(values):
        alpha = max(width / height, height / width) / (rest * ratio)

        def worst(row):
            beta = sum(row) ** 2 * alpha
            return max(max(row) / beta, beta / min(row))
        j = i + 1
        while j < len(values) and worst(values[i:j + 1]) <= worst(values[i:j]):
            j += 1
        row = sum(values[i:j])
        if width < height:
            sizes += [(width * v / row, height * row / rest) for v in values[i:j]]
            height -= height * row / rest
        else:
            sizes += [(width * row / rest, height * v / row) for v in values[i:j]]
            width -= width * row / rest
        rest, i = rest - row, j
    return sizes


def type_layout(area):
    """(squarify ratio, types whose name and sum go on one line), for the types in alphabetical order. At Plotly's own ratio a small
    type next to a huge one can become a column too narrow for its name; a higher ratio lays it out as a low, wide row instead."""
    for ratio in RATIOS:
        sizes = [squarify(area.tolist(), width, TILES_PX, ratio) for width in TREEMAP_WIDTHS]
        low = {g for row in sizes for g, (_, h) in zip(area.index, row) if h < TWO_LINES_PX[1]}
        if all(w >= (ONE_LINE_PX if g in low else TWO_LINES_PX)[0] and h >= (ONE_LINE_PX if g in low else TWO_LINES_PX)[1]
               for row in sizes for g, (w, h) in zip(area.index, row)):
            return ratio, low
    return 1, set()


def text_on(color):
    """Black or white, whichever reads better on a hex colour (WCAG contrast)."""
    r, g, b = (((c / 12.92) if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
               for c in (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    light = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return SURFACE if 1.05 / (light + 0.05) >= (light + 0.05) / 0.06 else INK


def treemap_figure(d):
    """d = damage_by_group_state_year (non-empty) -> disaster type > state > year. Only the years carry values (Plotly adds up the
    rest): the damage, times one factor per type that gives small types MIN_TYPE_AREA. The texts always show the real numbers."""
    total = d.damage.sum()
    by_type = d.groupby("disasterGroup").damage.sum().sort_index(key=lambda g: g.map(GROUP_SHORT))      # alphabetical
    area = type_areas(by_type / total)
    ratio, one_line = type_layout(area)
    factor = area / (by_type / total)
    nodes = []

    def add(id, parent, name, damage, color, full=None, of=None, value=0.0, more="", gap="<br>"):
        """of = (damage, name) of the level above, for the tooltip."""
        share = "<br>" + rtl(f"{pct(damage / of[0])} מהנזק של {of[1]}") if of else ""
        nodes.append(dict(id=id, parent=parent, label=rtl(name), value=value, color=color, font=text_on(color),
                          text=f"<b>{rtl(name)}</b>{gap}{fmt_money(damage)}",
                          hover=f"<b>{rtl(full or name)}</b><br>" + rtl(f"נזק מוערך: {fmt_money(damage)}") + share + more))

    add("all", "", f"כל סוגי האסון: {fmt_money(total)}", total, SURFACE, full="כל סוגי האסון")
    for g in by_type.index:
        color, of_type = GROUP_COLORS[g], (by_type[g], GROUP_SHORT[g])
        add(g, "all", GROUP_SHORT[g], by_type[g], color, full=GROUP_LABELS[g], of=(total, "כל סוגי האסון"),
            gap="  " if g in one_line else "<br>")
        years = d[d.disasterGroup == g]
        states = years.groupby("state").damage.sum()
        states = states[sorted(states.index, key=STATE_HE.get)]
        small = states[states < SMALL_STATE * by_type[g]]
        if len(small) < 2:                                    # nothing to group
            small = small[:0]
        for s, damage in states.drop(small.index).items():
            add(f"{g}/{s}", g, STATE_HE[s], damage, color, full=f"{STATE_HE[s]} ({s})", of=of_type)
        if len(small):
            name = f"עוד {len(small)} מדינות"
            add(f"{g}/more", g, name, small.sum(), tint(color), of=of_type)
            for s, damage in small.items():
                add(f"{g}/{s}", f"{g}/more", STATE_HE[s], damage, color, full=f"{STATE_HE[s]} ({s})", of=(small.sum(), f"{len(small)} המדינות הקטנות"))
        for r in years.sort_values("year").itertuples():
            note = f"<br>{year_note(r.year)}" if year_note(r.year) else ""
            add(f"{g}/{r.state}/{r.year}", f"{g}/{r.state}", str(r.year), r.damage,
                tint(color) if r.year >= FUNDING_INCOMPLETE_FROM else color, full=f"{GROUP_SHORT[g]}, {STATE_HE[r.state]}, {r.year}",
                of=(states[r.state], STATE_HE[r.state]), value=r.damage * factor[g], more=note + "<br><br>" + "<br>".join(r.names))
    n = pd.DataFrame(nodes)
    fig = go.Figure(go.Treemap(
        ids=n.id, parents=n.parent, labels=n.label, values=n.value, text=n.text, textinfo="text", hovertext=n.hover, hoverinfo="text",
        branchvalues="remainder", maxdepth=2, sort=False, textposition="middle center",
        tiling=dict(packing="squarify", squarifyratio=ratio, flip="x", pad=1),    # the first rectangle at the top right
        marker=dict(colors=n.color, depthfade=False, line=dict(color=SURFACE, width=1), pad=dict(t=HEADER_PX, l=0, r=0, b=0)),
        textfont=dict(size=17, color=n.font), pathbar=dict(visible=True, thickness=PATHBAR_PX, textfont=dict(size=16)),
        hoverlabel=dict(align="right")))
    return fig.update_layout(base_layout(height=TREEMAP_HEIGHT, margin=dict(l=10, r=10, t=PATHBAR_PX + 8, b=8),
                                         uniformtext=dict(minsize=11, mode="hide")))


def enlarged_note(d):
    """Which types are drawn larger than their damage, as one line of text, or ""."""
    share = d.groupby("disasterGroup").damage.sum() / d.damage.sum()
    small = share[share < type_areas(share) - 1e-9].sort_values(ascending=False)
    if small.empty:
        return ""
    listed = ", ".join(f"{GROUP_SHORT[g]} ({v:.1%} מהנזק)" for g, v in small.items())
    return (f"כדי שגם הסוגים הקטנים ייראו, הוגדלו ל-{MIN_TYPE_AREA:.0%} מהשטח: {listed}. שאר הסוגים, והמדינות והשנים בתוך כל סוג, "
            "ביחס האמיתי ביניהם. הסכומים והאחוזים הכתובים הם תמיד האמיתיים.")


def render_treemap(d):
    st.subheader("איפה ומתי נגרם הנזק של כל סוג אסון?")
    st.markdown(EXPLAIN_TREEMAP)
    st.plotly_chart(treemap_figure(d), use_container_width=True, theme=None, key="damage_treemap")
    if note := enlarged_note(d):
        st.caption(note)


def render(t, f):
    st.markdown(finding("damage_types"))
    st.caption(EXPLANATION)
    df = damage_by_year_group(t, f)
    if df.empty or df.damage.sum() <= 0:
        st.info(f"נתוני הנזק המוערך מתחילים ב-{MONEY_FROM}. בחרו בסרגל הצד טווח שנים שמגיע לפחות עד {MONEY_FROM}."
                if f.years[1] < MONEY_FROM else
                "אין נתוני נזק מוערך לסינון הנוכחי. בדקו את סוגי ההכרזה והאסון בסרגל הצד (להכרזות FM אין כספי PA).")
        return
    notes = []
    if f.years[0] < MONEY_FROM:
        notes.append(f"הנזק המוערך מוצג מ-{MONEY_FROM}.")
    if f.years[1] >= FUNDING_INCOMPLETE_FROM:
        notes.append(f"עיגולים בהירים (מ-{FUNDING_INCOMPLETE_FROM}): אסונות שעדיין מקבלים מימון.")
    if notes:
        st.caption("  \n".join(notes))
    percent = st.radio("הצגת הנזק המוערך", MODES, horizontal=True, key="damage_mode") == MODES[1]
    st.plotly_chart(damage_figure(df, percent, big_damage(t, f)), use_container_width=True, theme=None, key="damage_chart",
                    config=ZOOM_BUTTONS)
    if df[(df.year == 2001) & (df.disasterGroup == "Fire")].damage.sum() > 1e9:  # DR-1391-NY, filed as Fire
        st.caption("הנזק המוערך משריפות ב-2001 הוא כמעט כולו מתקפת 11 בספטמבר.")
    render_treemap(damage_by_group_state_year(t, f))
