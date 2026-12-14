"""Shared constants, palette and Hebrew labels for the Streamlit dashboard (app.py).

Palette = the dataviz skill's validated reference palette (light surface). Group/type orders below
were checked with its validate_palette.js: all hard gates pass; contrast WARN -> every chart ships
a legend or direct labels plus a table view.
"""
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

# Disaster groups: fixed order = stack order (largest group at the baseline) = palette slot order.
GROUP_ORDER = ["Hurricane/Tropical", "Severe Storm", "Flood", "Winter",
               "Other", "Geologic", "Biological", "Fire"]
GROUP_COLORS = {
    "Hurricane/Tropical": "#257de0", "Severe Storm": "#f47230", "Flood": "#00b894",
    "Winter": "#f2a600", "Other": "#ee7fac", "Geologic": "#008a17",
    "Biological": "#6a4ce2", "Fire": "#ec4647",
}
GROUP_LABELS = {
    "Hurricane/Tropical": "הוריקן וסערה טרופית", "Severe Storm": "סערה קשה וטורנדו",
    "Flood": "שיטפון", "Winter": "חורף (שלג וקרח)", "Other": "אחר",
    "Geologic": "גיאולוגי", "Biological": "ביולוגי (קורונה)", "Fire": "שריפה",
}

DECL_TYPES = ["DR", "EM", "FM"]
DECL_COLORS = {"DR": "#008a17", "EM": "#6a4ce2", "FM": "#ec4647"}   # validated all-pairs
DECL_LABELS = {"DR": "אסון גדול (DR)", "EM": "חירום (EM)", "FM": "סיוע בכיבוי שריפה (FM)"}

# One meaning, one color, across the whole dashboard. The categorical hues belong to the disaster groups,
# so the money measures, which appear in three views, are neutral inks by role (a reused hue would make
# view 2's blue Hurricane segment read as "the federal part").
DAMAGE_COLOR = "#8c8c8c"      # estimated rebuild cost ("damage"): mid gray, 3.4:1 on white
FEDERAL_COLOR = "#191919"     # federal funding: primary ink
SERIES_COLOR = "#257de0"      # any single-series chart
CONTEXT_COLOR = "#c2c2c2"     # data outside the selected range / de-emphasised
SELECTION_FILL = "rgba(37,125,224,0.08)"   # shaded selected-year band

_BLUE_STEPS = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced",
               "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]
SEQUENTIAL_BLUE = [[i / (len(_BLUE_STEPS) - 1), c] for i, c in enumerate(_BLUE_STEPS)]
# Diverging: red = below the median, gray = the median, blue = above (equal steps per arm).
DIVERGING_RED_BLUE = [[0.0, "#b3262a"], [0.25, "#ec8a8a"], [0.5, "#efefef"],
                      [0.75, "#84b9f3"], [1.0, "#1757ac"]]

INK, INK_2 = "#191919", "#666666"
GRID, AXIS, SURFACE, NO_DATA = "#e7e7e7", "#c2c2c2", "#ffffff", "#f3f3f3"
FONT_FAMILY = 'system-ui, -apple-system, "Segoe UI", Arial, sans-serif'

MONTHS_HE = ["ינו׳", "פבר׳", "מרץ", "אפר׳", "מאי", "יוני",
             "יולי", "אוג׳", "ספט׳", "אוק׳", "נוב׳", "דצמ׳"]


def base_layout(**overrides):
    """Common Plotly layout: white surface, system sans, recessive chrome."""
    layout = dict(
        template="plotly_white",
        font=dict(family=FONT_FAMILY, size=13, color=INK),
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
        margin=dict(l=10, r=10, t=30, b=10),
        hoverlabel=dict(font=dict(family=FONT_FAMILY, size=13)),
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


# Injected once by app.py. Hebrew text runs right-to-left; Plotly charts, dataframes and the slider track stay
# LTR (an inherited rtl flips SVG text anchors). Multiselect chips are gray so that blue keeps its data meaning.
RTL_CSS = f"""<style>
[data-testid="stSidebarUserContent"], [data-testid="stMarkdownContainer"], [data-testid="stCaptionContainer"],
[data-testid="stHeading"], [data-testid="stMetric"], [data-testid="stExpander"], [data-testid="stAlert"],
[data-testid="stWidgetLabel"], [data-testid="stCheckbox"], [data-testid="stRadio"], [data-testid="stSelectbox"],
[data-testid="stMultiSelect"], [data-testid="stTooltipContent"], [data-testid="stVirtualDropdown"],
[data-testid="stButton"]
{{direction: rtl; text-align: right;}}
[data-testid="stPlotlyChart"], [data-testid="stDataFrame"], [data-baseweb="slider"] {{direction: ltr; text-align: left;}}
/* BaseWeb spaces controls with physical left/right properties: mirror them for rtl */
[data-testid="stWidgetLabel"] > div:has(> [data-testid="stTooltipIcon"]) {{justify-content: flex-start; margin-right: .3rem;}}
[data-testid="stWidgetLabel"] > label:has([data-testid="stTooltipIcon"]) {{margin-right: .3rem;}}
[data-testid="stCheckbox"] [data-baseweb="checkbox"] > div:last-child,
[data-testid="stRadio"] [data-baseweb="radio"] > div:last-child {{padding-left: 0; padding-right: 8px;}}
[data-testid="stRadio"] [data-baseweb="radio"] {{margin-right: 0; margin-left: 1rem;}}
[data-testid="stMultiSelect"] [data-baseweb="tag"] {{background-color: {GRID} !important; color: {INK} !important;}}
[data-testid="stMultiSelect"] [data-baseweb="tag"] > span:first-child {{max-width: none;}}
[data-testid="stMultiSelect"] [data-baseweb="tag"] > span:last-child {{margin-left: 0; margin-right: 8px;}}
/* one type scale in the main area: page title > section question > chart title (the sidebar keeps its own) */
[data-testid="stAppViewBlockContainer"] h1 {{font-size: 2.25rem;}}
[data-testid="stAppViewBlockContainer"] h2 {{font-size: 1.75rem;}}
[data-testid="stAppViewBlockContainer"] h3 {{font-size: 1.3rem;}}
</style>"""
