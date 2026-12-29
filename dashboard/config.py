"""Shared constants, palette and Hebrew labels for the Streamlit dashboard (app.py).

Palette = the dataviz skill's validated reference palette (light surface). Group/type orders below
were checked with its validate_palette.js: all hard gates pass; contrast WARN -> every chart ships
a legend or direct labels plus a table view.
"""
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "processed"
GEOJSON_PATH = ROOT / "data" / "geo" / "us_counties_fips.geojson"

# Data rules - must match src/prepare_data.py (the tests compare them).
MONEY_FROM = 1999                 # PA money is reliable from 1999 (report 2.1)
FUNDING_INCOMPLETE_FROM = 2024    # disasters from 2024 on are still receiving obligations
PARTIAL_YEAR = 2026               # snapshot ends Oct-Nov 2026
MIN_DAMAGE_FOR_RATIO = 1_000_000  # county funding ratio omitted below $1M damage
RATIO_RANGE = (0.25, 1.0)         # ... or when the ratio falls outside this range
FIRST_YEAR, LAST_YEAR = 1953, 2026
DEFAULT_YEARS = (1999, 2023)      # default filter = reliable money years
CPI_BASE_YEAR = 2025              # real dollars = dollars of this year (CPI-U annual average, data/processed/cpi_annual.csv)
INDEX_BASE_YEARS = (1999, 2003)   # index mode of the timeline: mean of these years = 100
INDEX_SMOOTH = 3                  # ... and a centred rolling mean over this many years

# Disaster groups: most to least damage (1999-2023, COVID included), and "Other" always last. The filter pills and
# view 3 use this order; view 2 re-sorts its rows by the damage in the current filter.
GROUP_ORDER = ["Hurricane/Tropical", "Biological", "Severe Storm", "Fire",
               "Flood", "Winter", "Geologic", "Other"]
COVID_GROUP = "Biological"        # holds only COVID-19, so the COVID switch controls it and it has no filter pill
FILTER_GROUPS = [g for g in GROUP_ORDER if g != COVID_GROUP]
# Colours that fit the types: fire red, flood blue, winter ice blue, storm amber, geologic light green, "Other" gray.
# Checked with the dataviz validator in the row orders of views 2 and 3: neighbours can be told apart, also under
# colour blindness. The light ones are under 3:1 on white, so every row carries its name and its values.
GROUP_COLORS = {
    "Hurricane/Tropical": "#7b4fc9", "Severe Storm": "#f2a600", "Flood": "#2272d9",
    "Winter": "#45b5e0", "Other": "#8a8f98", "Geologic": "#6cbf3f",
    "Biological": "#00a08a", "Fire": "#e5393b",
}
GROUP_LABELS = {
    "Hurricane/Tropical": "הוריקן וסערה טרופית", "Severe Storm": "סערה קשה וטורנדו",
    "Flood": "שיטפון", "Winter": "חורף (שלג וקרח)", "Other": "אחר",
    "Geologic": "גיאולוגי", "Biological": "ביולוגי (קורונה)", "Fire": "שריפה",
}
# Short names, for the rectangles of the treemap (view 2)
GROUP_SHORT = {
    "Hurricane/Tropical": "הוריקן", "Severe Storm": "סערה", "Flood": "שיטפון", "Winter": "חורף", "Other": "אחר",
    "Geologic": "גיאולוגי", "Biological": "קורונה", "Fire": "שריפה",
}
STATE_HE = {
    "AL": "אלבמה", "AK": "אלסקה", "AZ": "אריזונה", "AR": "ארקנסו", "CA": "קליפורניה", "CO": "קולורדו", "CT": "קונטיקט",
    "DE": "דלאוור", "DC": "וושינגטון די. סי.", "FL": "פלורידה", "GA": "ג׳ורג׳יה", "HI": "הוואי", "ID": "איידהו", "IL": "אילינוי",
    "IN": "אינדיאנה", "IA": "איווה", "KS": "קנזס", "KY": "קנטקי", "LA": "לואיזיאנה", "ME": "מיין", "MD": "מרילנד",
    "MA": "מסצ׳וסטס", "MI": "מישיגן", "MN": "מינסוטה", "MS": "מיסיסיפי", "MO": "מיזורי", "MT": "מונטנה", "NE": "נברסקה",
    "NV": "נבדה", "NH": "ניו המפשייר", "NJ": "ניו ג׳רזי", "NM": "ניו מקסיקו", "NY": "ניו יורק", "NC": "צפון קרוליינה",
    "ND": "צפון דקוטה", "OH": "אוהיו", "OK": "אוקלהומה", "OR": "אורגון", "PA": "פנסילבניה", "RI": "רוד איילנד",
    "SC": "דרום קרוליינה", "SD": "דרום דקוטה", "TN": "טנסי", "TX": "טקסס", "UT": "יוטה", "VT": "ורמונט", "VA": "וירג׳יניה",
    "WA": "וושינגטון", "WV": "מערב וירג׳יניה", "WI": "ויסקונסין", "WY": "ויומינג", "PR": "פוארטו ריקו", "VI": "איי הבתולה",
    "GU": "גואם", "AS": "סמואה האמריקנית", "MP": "איי מריאנה הצפוניים", "FM": "מיקרונזיה", "MH": "איי מרשל", "PW": "פלאו",
}

# Party of a state = the party it voted for in all seven presidential elections of 2000-2024; any other state is "swing".
# Territories do not vote for president, so they are in none. Source: National Archives, Electoral College results.
STATE_PARTY = {
    "D": ["CA", "CT", "DE", "DC", "HI", "IL", "ME", "MD", "MA", "MN", "NJ", "NY", "OR", "RI", "VT", "WA"],
    "R": ["AL", "AK", "AR", "ID", "KS", "KY", "LA", "MS", "MO", "MT", "NE", "ND", "OK", "SC", "SD", "TN", "TX", "UT", "WV", "WY"],
    "swing": ["AZ", "CO", "FL", "GA", "IN", "IA", "MI", "NV", "NH", "NM", "NC", "OH", "PA", "VA", "WI"],
}
# Party of the president per money year. A year a president took office belongs to the new one (in office from 20 January).
PRESIDENT_PARTY = {y: "D" if y <= 2000 or 2009 <= y <= 2016 or 2021 <= y <= 2024 else "R" for y in range(MONEY_FROM, LAST_YEAR + 1)}
STATE_PARTY_LABELS = {"D": "מדינות דמוקרטיות", "R": "מדינות רפובליקניות", "swing": "מדינות מתנדנדות"}
PRESIDENT_LABELS = {"D": "נשיא דמוקרטי", "R": "נשיא רפובליקני"}
PARTY_COLORS = {"D": "#1757ac", "R": "#b3262a"}      # the parties' own colours; used only in view 4's party charts

DECL_TYPES = ["DR", "EM", "FM"]
# Declaration types get their own muted family (brown / lavender-gray / tan), outside the disaster-group hues:
# no hue means both a declaration type and a disaster group, and DR/FM are no longer a red-green pair.
# Contrast on white >= 3:1; pairwise CIELAB distance >= 44 under normal vision, deuteranopia and protanopia (simulated, Machado 2009).
DECL_COLORS = {"DR": "#5b4636", "EM": "#8c80b8", "FM": "#b8873a"}
DECL_LABELS = {"DR": "אסון גדול (DR)", "EM": "חירום (EM)", "FM": "סיוע בכיבוי שריפה (FM)"}

# One meaning, one color, across the whole dashboard. The categorical hues belong to the disaster groups,
# so the money measures, which appear in three views, are neutral inks by role (a reused hue would make
# view 2's blue Hurricane segment read as "the federal part").
DAMAGE_COLOR = "#8c8c8c"      # estimated rebuild cost ("damage"): mid gray, 3.4:1 on white
FEDERAL_COLOR = "#191919"     # federal funding: primary ink
SERIES_COLOR = "#257de0"      # any single-series chart
CONTEXT_COLOR = "#c2c2c2"     # data outside the selected range / de-emphasised
SELECTION_FILL = "rgba(25,25,25,0.06)"     # shaded selected-year band: neutral, blue is a data colour

_BLUE_STEPS = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced",
               "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]
SEQUENTIAL_BLUE = [[i / (len(_BLUE_STEPS) - 1), c] for i, c in enumerate(_BLUE_STEPS)]
# Diverging: red = below the median, gray = the median, blue = above (equal steps per arm).
DIVERGING_RED_BLUE = [[0.0, "#b3262a"], [0.25, "#ec8a8a"], [0.5, "#efefef"],
                      [0.75, "#84b9f3"], [1.0, "#1757ac"]]

# Money in views 1-2 (user's choice, 21.12.26): blue lines in the timeline; green (low) to red (high) by value in the
# monthly damage bars and the state ranking. Bar length already shows the value, so the colour only repeats it.
TREND_DAMAGE, TREND_FEDERAL = "#84b9f3", "#1757ac"
GREEN_RED = [[0.0, "#2e9e4f"], [0.5, "#f2c94c"], [1.0, "#c62828"]]


def green_red(values):
    """One colour per value on GREEN_RED, scaled from 0 to the largest value."""
    from plotly.colors import sample_colorscale
    top = max(max(values, default=0), 1e-12)
    return sample_colorscale(GREEN_RED, [min(max(v / top, 0), 1) for v in values])


INK, INK_2 = "#191919", "#666666"
GRID, AXIS, SURFACE, NO_DATA = "#e7e7e7", "#c2c2c2", "#ffffff", "#f3f3f3"
FONT_FAMILY = 'system-ui, -apple-system, "Segoe UI", Arial, sans-serif'

MONTHS_HE = ["ינו׳", "פבר׳", "מרץ", "אפר׳", "מאי", "יוני",
             "יולי", "אוג׳", "ספט׳", "אוק׳", "נוב׳", "דצמ׳"]


# Season names and their month labels (view 3) share a colour, so a month reads as part of its season. Text only:
# the summer is a dark yellow, because a bright one is unreadable on white.
SEASON_COLORS = {"חורף": "#1b64be", "אביב": "#2e7d32", "קיץ": "#856300", "סתיו": "#7c4a21"}


@dataclass(frozen=True)
class Event:
    """What happened in one (year, disaster group). tests/test_findings.py checks titles, states and share on the data."""
    what: str        # the tooltip's first line
    where: str       # where most of that year's damage of the group was, after "share% מהנזק: "
    share: str
    titles: tuple    # words in FEMA's declaration titles
    states: tuple


# The years that stand out in view 1, and every circle of view 2 that reaches the size of "Fire 2001"
EVENTS = {
    (2001, "Fire"): Event("מתקפת 11 בספטמבר", "ניו יורק", "98%", ("FIRES AND EXPLOSIONS",), ("NY",)),
    (2004, "Hurricane/Tropical"): Event("בעיקר ההוריקנים איוון, פרנסס, צ׳רלי וג׳ין", "פלורידה", "85%",
                                        ("IVAN", "FRANCES", "CHARLEY", "JEANNE"), ("FL",)),
    (2005, "Hurricane/Tropical"): Event("בעיקר הוריקן קתרינה", "לואיזיאנה ומיסיסיפי", "86%",
                                        ("KATRINA",), ("LA", "MS")),
    (2008, "Hurricane/Tropical"): Event("בעיקר ההוריקנים אייק וגוסטב", "טקסס ולואיזיאנה", "98%", ("IKE", "GUSTAV"), ("TX", "LA")),
    (2012, "Hurricane/Tropical"): Event("בעיקר הוריקן סנדי", "ניו יורק וניו ג׳רזי", "96%", ("SANDY",), ("NY", "NJ")),
    (2017, "Hurricane/Tropical"): Event("בעיקר ההוריקנים מריה ואירמה", "פוארטו ריקו ואיי הבתולה", "92%",
                                        ("MARIA", "IRMA"), ("PR", "VI")),
    (2018, "Hurricane/Tropical"): Event("בעיקר ההוריקנים מייקל ופלורנס", "פלורידה וצפון קרוליינה", "82%",
                                        ("MICHAEL", "FLORENCE"), ("FL", "NC")),
    (2020, "Hurricane/Tropical"): Event("בעיקר הוריקן לורה", "לואיזיאנה", "67%", ("LAURA",), ("LA",)),
    (2021, "Hurricane/Tropical"): Event("בעיקר הוריקן אידה", "לואיזיאנה, ניו יורק וניו ג׳רזי", "95%",
                                        ("IDA",), ("LA", "NY", "NJ")),
    (2022, "Hurricane/Tropical"): Event("בעיקר ההוריקנים איאן ופיונה", "פלורידה ופוארטו ריקו", "99%",
                                        ("IAN", "FIONA"), ("FL", "PR")),
    (2024, "Hurricane/Tropical"): Event("בעיקר ההוריקנים הלן ומילטון",
                                        "צפון קרוליינה, פלורידה, ג׳ורג׳יה וטנסי", "83%",
                                        ("HELENE", "MILTON"), ("NC", "FL", "GA", "TN")),
    (2020, "Biological"): Event("מגפת הקורונה", "", "", ("COVID",), ()),
}


def base_layout(**overrides):
    """Common Plotly layout: white surface, system sans, recessive chrome."""
    layout = dict(
        template="plotly_white",
        font=dict(family=FONT_FAMILY, size=15, color=INK),
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
        margin=dict(l=10, r=10, t=30, b=10),
        hoverlabel=dict(font=dict(family=FONT_FAMILY, size=15)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(color=INK_2)),
    )
    layout.update(overrides)
    return layout


def style_axes(fig):
    """Hairline grid and axes on every subplot."""
    fig.update_xaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=INK_2))
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=INK_2))
    return fig


def fmt_money(x):
    """$1.2B / $340M / $12K; '—' for missing."""
    if x is None or x != x:
        return "—"
    a = abs(x)
    if a >= 1e9:
        return f"${x / 1e9:,.1f}B"
    if a >= 1e6:
        return f"${x / 1e6:,.0f}M"
    return f"${x / 1e3:,.0f}K"


# What the default selection shows (1999-2023, real dollars, no COVID). Fixed text that ignores the filters;
# tests/test_findings.py recomputes every number. "\\$" because Streamlit markdown reads $...$ as LaTeX.
ANSWER = (
    "**לא בהכרח.** מאז 1999 מספר ההכרזות יציב, אבל הנזק המוערך בשנה טיפוסית גדל מ-\\$2.7B ל-\\$8.8B. ב-2011 וב-2022 הנזק המוערך היה "
    "דומה, ובכל זאת המימון הפדרלי עלה מ-68% ל-89%.\n\n"
    "**מה אי אפשר לדעת:** עיקר הזינוק במספר ההכרזות קרה לפני 1999, ונתוני הנזק המוערך והמימון מתחילים רק ב-1999. "
    "לכן לא ידוע אם הזינוק נבע מיותר נזק מוערך או משינוי במדיניות.")
FINDINGS = {
    "trends": "מספר ההכרזות יציב מאז 1999, אבל הנזק המוערך בשנה טיפוסית גדל בערך פי 3. החלק הפדרלי היה 84%–89% "
              "בשנים 2020–2023, לעומת 73% בשנים 1999–2007.",
    "damage_types": "הוריקנים וסערות טרופיות אחראים ל-73% מהנזק המוערך. שלוש שנות שיא, 2005, 2012 ו-2017, מרכזות 60% "
                    "ממנו, ובכל אחת מהן לפחות 96% מהנזק המוערך הוא מהוריקנים.",
    "seasonality": "81% מהנזק המוערך נגרם באסונות שהתחילו באוגוסט–אוקטובר, עונת ההוריקנים. הכרזות החורף מרוכזות "
                   "בדצמבר–פברואר (81%), והשיטפונות מגיעים לשיא באביב (47%).",
    "geography": "פוארטו ריקו, לואיזיאנה וניו יורק קיבלו יחד 50% מהמימון הפדרלי.",
}


# The shorter lines on the opening page's cards; the pages themselves show FINDINGS
CARDS = {
    "trends": "לא: מספר ההכרזות יציב, אבל הנזק המוערך גדל פי 3.",
    "damage_types": "הוריקנים, 73% מהנזק המוערך.",
    "seasonality": "81% באוגוסט–אוקטובר, עונת ההוריקנים.",
    "geography": "מחצית המימון לשלוש: פוארטו ריקו, לואיזיאנה, ניו יורק.",
}


# Each view page's title, shown in the dark band at the top
PAGE_TITLES = {
    "trends": "האם יותר הכרזות אומרות יותר נזק מוערך?",
    "damage_types": "אילו סוגי אסון אחראים לקפיצות בנזק המוערך?",
    "seasonality": "מתי בשנה פוגע כל סוג אסון, ומתי נגרם הנזק המוערך?",
    "geography": "לאן הולך הכסף הפדרלי?",
    "central": "למה יש יותר הכרזות: יותר נזק או שינוי במדיניות?",
}


def finding(view):
    """The finding of one view module as markdown, with the selection it holds for."""
    return f"**מה מצאנו** (1999–2023, בלי קורונה, בלי קשר למסננים): {FINDINGS[view]}"


SIDEBAR_PX = 280              # the filters panel on windows under WIDE_PX; from there on it takes a third of the window
WIDE_PX = 1360
BANNER_KEY = "banner"         # key of the dark band behind the page pills and the page title
BANNER = "#1f2d3d"            # near-neutral, so it does not read as one of the data colours
CARD_KEY = "key_year"         # start of the keys of the extreme-year cards (view 1)
NAV_KEY = "page_nav"          # key of the page pills (app.py); its container gets the class st-key-page_nav

# A Hebrew browser makes the slider place its handles right-to-left: turn the blue fill and end labels the same way
RTL_BROWSER_CSS = """<style>
[data-testid="stSlider"] [role="group"] > [data-orientation] > :first-child {scale: -1 1;}
[data-testid="stSlider"] [data-testid="stSliderTickBar"] {direction: rtl;}
</style>"""

# Injected once by app.py. Hebrew text runs right-to-left; Plotly charts, dataframes and the slider track stay
# LTR (an inherited rtl flips SVG text anchors). Multiselect chips are gray so that blue keeps its data meaning.
RTL_CSS = f"""<style>
[data-testid="stSidebarUserContent"], [data-testid="stMarkdownContainer"], [data-testid="stCaptionContainer"],
[data-testid="stHeading"], [data-testid="stMetric"], [data-testid="stExpander"], [data-testid="stAlert"],
[data-testid="stWidgetLabel"], [data-testid="stCheckbox"], [data-testid="stRadio"], [data-testid="stSelectbox"],
[data-testid="stMultiSelect"], [data-testid="stTooltipContent"], [data-testid="stVirtualDropdown"],
[data-testid="stButton"], [data-testid="stSidebarNavItems"], [data-testid="stPageLink"]
{{direction: rtl; text-align: right;}}
[data-testid="stPlotlyChart"], [data-testid="stDataFrame"], [data-baseweb="slider"],
[data-testid="stSliderTickBar"], [data-testid="stSliderTickBarMin"], [data-testid="stSliderTickBarMax"] {{direction: ltr; text-align: left;}}
/* Plotly's toolbar gets its own strip above the chart: at the top right it covered right-aligned titles and keys */
:is([data-testid="stPlotlyChart"], .stPlotlyChart) {{box-shadow: 0 -28px 0 {SURFACE};}}  /* the class is Streamlit 1.37's name */
/* a shadow and a margin, not padding: padding made the box scroll and cut off the x axis title */
[data-testid="stElementContainer"]:has([data-testid="stPlotlyChart"]) {{overflow: visible; margin-top: 28px;}}
:is([data-testid="stPlotlyChart"], .stPlotlyChart) .modebar-container {{top: -28px !important;}}
/* newer Streamlit clips the chart's own box, which hid the toolbar in that strip */
:is([data-testid="stPlotlyChart"], .stPlotlyChart) .js-plotly-plot {{overflow: visible !important;}}
/* newer Streamlit left-aligns lists and shrinks radios, buttons and page links to their content, on the left */
[data-testid="stMarkdownContainer"] :is(ul, ol, li) {{text-align: right;}}
[data-testid="stMarkdownContainer"] :is(ul, ol) {{padding-left: 0; padding-right: 1.2rem;}}
[data-testid="stMarkdownContainer"] li {{margin-left: 0; margin-right: 0; padding-left: 0; padding-right: .3rem;}}
[data-testid="stElementContainer"]:has(> :is([data-testid="stRadio"], [data-testid="stCheckbox"], [data-testid="stButton"], [data-testid="stPageLink"])) {{margin-left: auto;}}
[data-testid="stMetricLabel"] > span:has([data-testid="stTooltipIcon"]),
[data-testid="stCheckbox"] [data-testid="stWidgetLabel"] > span:has([data-testid="stTooltipIcon"]) {{margin-left: 0; margin-right: 6px;}}
/* BaseWeb spaces controls with physical left/right properties: mirror them for rtl */
[data-testid="stWidgetLabel"] > div:has(> [data-testid="stTooltipIcon"]) {{justify-content: flex-start; margin-right: .3rem;}}
[data-testid="stWidgetLabel"] > label:has([data-testid="stTooltipIcon"]) {{margin-right: .3rem;}}
[data-testid="stCheckbox"] [data-baseweb="checkbox"] > div:last-child,
[data-testid="stRadio"] [data-baseweb="radio"] > div:last-child {{padding-left: 0; padding-right: 8px;}}
[data-testid="stRadio"] [data-baseweb="radio"] {{margin-right: 0; margin-left: 1rem;}}
[data-testid="stMultiSelect"] :is([data-baseweb="tag"], [data-tag]) {{background-color: {GRID} !important; color: {INK} !important;}}
[data-testid="stMultiSelect"] [data-baseweb="tag"] > span:first-child {{max-width: none;}}
[data-testid="stMultiSelect"] [data-baseweb="tag"] > span:last-child {{margin-left: 0; margin-right: 8px;}}
[data-testid="stMultiSelect"] [data-tag] > button {{padding-left: 0; padding-right: 8px;}}
/* the filters: a fixed, narrow panel on the right (no drag-to-resize), with small controls */
[data-testid="stAppViewContainer"] {{flex-direction: row-reverse;}}
/* filters take a third of the window. Narrow windows, where a third leaves the page too little room, keep SIDEBAR_PX.
   A closed panel is marked data-collapsed, in older Streamlit aria-expanded="false" */
[data-testid="stSidebar"]:not([aria-expanded="false"], [data-collapsed="true"]) {{--filters: {SIDEBAR_PX}px;
  width: var(--filters) !important; min-width: var(--filters) !important; max-width: var(--filters) !important;}}
@media (min-width: {WIDE_PX}px) {{[data-testid="stSidebar"]:not([aria-expanded="false"], [data-collapsed="true"]) {{--filters: calc(100vw / 3);}}}}
[data-testid="stSidebar"] div[style*="col-resize"] {{display: none !important;}}
/* ... so its open/close arrows sit on the right and point the other way */
[data-testid="stToolbar"] > div:has([data-testid="stExpandSidebarButton"]) {{flex-direction: row-reverse;}}
:is([data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapseButton"]) [data-testid="stIconMaterial"] {{transform: scaleX(-1);}}
[data-testid="stSidebarContent"] {{padding: 0;}}
[data-testid="stSidebarUserContent"] {{padding: 0 .75rem 1.5rem;}}
[data-testid="stSidebarUserContent"] h2 {{font-size: 1.1rem; padding: 0;}}
[data-testid="stSidebarUserContent"] :is(p, label, [data-testid="stWidgetLabel"] p, button) {{font-size: .9rem;}}
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"] {{gap: .55rem;}}
/* type filters: small toggle pills, gray when on (blue keeps its data meaning), outlined and faded when off */
[data-testid="stSidebarUserContent"] [data-testid="stButtonGroup"] > div {{gap: .3rem;}}
[data-testid="stSidebarUserContent"] [data-testid="stButtonGroup"] button {{min-height: 0; padding: .1rem .6rem;}}
[data-testid="stSidebarUserContent"] [data-testid="stButtonGroup"] button p {{font-size: .85rem;}}
/* in the wide panel the pills scale with it, so the first six disaster types fill one row and "אחר" goes under them */
@media (min-width: {WIDE_PX}px) {{
  [data-testid="stSidebarUserContent"] {{container-type: inline-size;}}
  [data-testid="stSidebarUserContent"] [data-testid="stButtonGroup"] [role="toolbar"] {{width: 100%; max-width: none; gap: .6cqi;}}
  [data-testid="stSidebarUserContent"] [data-testid="stButtonGroup"] [role="toolbar"] button {{padding: .7cqi 1.6cqi;}}
  [data-testid="stSidebarUserContent"] [data-testid="stButtonGroup"] [role="toolbar"] button :is(p, div) {{font-size: min(2.5cqi, .9rem);}}
  [data-testid="stSidebarUserContent"] :is(.st-key-groups, .st-key-groups [data-testid="stButtonGroup"]) {{width: 100% !important;}}
  [data-testid="stSidebarUserContent"] .st-key-groups [data-testid="stButtonGroup"] [role="toolbar"] {{display: grid; grid-template-columns: repeat(6, auto);}}
  [data-testid="stSidebarUserContent"] .st-key-groups [data-testid="stButtonGroup"] [role="toolbar"] button {{padding: .7cqi .8cqi; min-width: 0; max-width: none;}}
  .st-key-groups [role="toolbar"] button:not(:last-child) {{width: 100%;}}
  .st-key-groups [role="toolbar"] button:last-child {{justify-self: start;}}
}}
[data-testid="stSidebarUserContent"] [data-testid="stBaseButton-pillsActive"] {{background-color: {GRID}; border-color: {INK_2}; color: {INK};}}
[data-testid="stSidebarUserContent"] [data-testid="stBaseButton-pills"] {{color: #8c8c8c; border-style: dashed;}}
[data-testid="stSidebarUserContent"] [data-testid="stButton"] button {{min-height: 0; padding: .2rem .5rem;}}
[data-testid="stSidebarUserContent"] [data-testid="stSliderTickBar"], [data-testid="stSidebarUserContent"] [data-testid="stSliderThumbValue"] {{font-size: .85rem;}}
[data-testid="stExpander"] summary [data-testid="stIconMaterial"] {{margin-left: .35rem;}}
/* readable for older viewers on a shared screen: captions at full size and darker than Streamlit's pale gray */
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{font-size: .95rem; color: #4d4d4d; opacity: 1;}}
/* the page menu: a row of rounded pills at the top of every page, the open page in white */
[data-testid="stButtonGroup"] {{direction: rtl;}}
/* the opening page alone in the top row, the five numbered pages in one low row under it; only a phone-wide window wraps them */
.st-key-{NAV_KEY} [data-testid="stButtonGroup"] > div {{display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: .35rem;}}
.st-key-{NAV_KEY} [data-testid="stButtonGroup"] > div > button:nth-child(2) {{grid-column-start: 1;}}   /* page 1 starts the second row, under the opening page */
@media (max-width: 700px) {{.st-key-{NAV_KEY} [data-testid="stButtonGroup"] > div {{grid-template-columns: repeat(2, minmax(0, 1fr));}}}}
.st-key-{NAV_KEY} button {{border-radius: 999px !important; padding: .1rem .4rem; min-height: 1.7rem;}}
.st-key-{NAV_KEY} button p {{font-size: .85rem; white-space: nowrap;}}
[data-testid="stPageLink"] p {{font-weight: 600;}}
/* opening-page cards: the title starts at the text's right edge (undo the link's side padding), equal heights */
[data-testid="stPageLink"] a {{position: relative; right: -.5rem;}}
[data-testid="stColumn"]:has([data-testid="stPageLink"]) :is([data-testid="stVerticalBlock"], [data-testid="stLayoutWrapper"]) {{height: 100%;}}
/* the extreme-year cards on view 1: equal heights, white like the other cards */
[data-testid="stColumn"]:has([class*="st-key-{CARD_KEY}"]) :is([data-testid="stVerticalBlock"], [data-testid="stLayoutWrapper"]) {{height: 100%;}}
[class*="st-key-{CARD_KEY}"] {{background: {SURFACE};}}
/* view 3's type box: as wide as its text, on the right */
.st-key-season_type {{max-width: 22rem; margin-left: auto;}}
/* one type scale in the main area: page title > section question > chart title (the sidebar keeps its own) */
:is([data-testid="stAppViewBlockContainer"], [data-testid="stMainBlockContainer"]) h1 {{font-size: 2.25rem;}}
:is([data-testid="stAppViewBlockContainer"], [data-testid="stMainBlockContainer"]) h2 {{font-size: 1.75rem;}}
:is([data-testid="stAppViewBlockContainer"], [data-testid="stMainBlockContainer"]) h3 {{font-size: 1.3rem;}}
/* the dark band: Streamlit's top bar and the banner under it, stretched to the full width by a clipped shadow */
[data-testid="stHeader"] {{background: {BANNER}; height: 2.25rem; min-height: 2.25rem;}}
[data-testid="stHeader"] :is(button, a, span, svg) {{color: {SURFACE} !important;}}
[data-testid="stMainBlockContainer"] {{padding: 2.25rem 2.5rem 5rem;}}   /* narrow sides: the page has two thirds of the window */
.st-key-{BANNER_KEY} {{background: {BANNER}; padding: 0 0 .25rem; gap: .25rem; box-shadow: 0 0 0 100vmax {BANNER}; clip-path: inset(-4rem -100vmax 0);}}
.st-key-{BANNER_KEY} :is(h1, h2) {{color: {SURFACE};}}
.st-key-{BANNER_KEY} [data-testid="stHeading"] :is(h1, h2) {{font-size: 1.35rem; padding: .2rem 0;}}   /* a low band */
.st-key-{BANNER_KEY} [data-testid="stHeading"] [data-testid="stMarkdownContainer"] {{margin-bottom: 0;}}
.st-key-{NAV_KEY} button {{background: transparent; border-color: #8fa0b3; color: {SURFACE};}}
.st-key-{NAV_KEY} button:hover {{background: #34465a;}}
/* the open page: Streamlit marks it with data-selected, versions before that with the test id */
.st-key-{NAV_KEY} button:is([data-selected="true"], [data-testid="stBaseButton-pillsActive"]) {{background: {SURFACE} !important; border-color: {SURFACE} !important; color: {BANNER} !important;}}
/* white cards on the gray page: charts, number tiles, opening-page links */
:is([data-testid="stPlotlyChart"], .stPlotlyChart), [data-testid="stMetric"],
[data-testid="stColumn"]:has([data-testid="stPageLink"]) {{background: {SURFACE}; border-radius: .5rem;}}
[data-testid="stMetric"] {{padding: .75rem .9rem;}}
[data-testid="stMetricLabel"] p {{font-size: .82rem;}}   /* "נזק מוערך (עלות שיקום)" fits beside its help icon */
</style>"""
