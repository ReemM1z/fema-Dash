"""FEMA disasters and the federal response, 1953-2026. Entry point: streamlit run app.py

The shell only: page menu, header, global sidebar filters, KPI row and footer. Each menu page is a view module in
dashboard/views/ with render(t, f); main() imports them late so the shell can be tested on its own.
"""
from copy import copy
from importlib import import_module

import streamlit as st

from dashboard import config as C
from dashboard.data import Filters, kpis, load_tables

# Session-state contract shared with the views: the sidebar filters and the map focus.
DEFAULTS = {"year_range": C.DEFAULT_YEARS, "include_covid": False, "real_dollars": True, "decl_types": C.DECL_TYPES,
            "groups": C.FILTER_GROUPS, "map_state": None, "county_pick": None, "all_years": False, "season_type": None, "season_name": None}
# Widgets that live on one page only: Streamlit drops their state when another page opens, unless it is set again.
PAGE_WIDGETS = ["map_state", "county_pick", "all_years", "season_type", "timeline_mode", "damage_mode", "map_measure"]
NAV_KEY, NAV_TARGET = C.NAV_KEY, "page_nav_target"   # the page pills at the top, and the page a click asked for
ORDERED = {"decl_types": C.DECL_TYPES, "groups": C.FILTER_GROUPS}   # type filters kept in this order, whatever the click order

# The menu pages after the opening page: view module (also the URL), menu title, the question it answers.
PAGES = [("trends", "מגמות לאורך זמן", "האם הנזק המוערך עלה עם ההכרזות?"),
         ("damage_types", "סוגי אסון", "מי אחראי לקפיצות?"),
         ("seasonality", "עונתיות", "מתי נגרם הנזק המוערך?"),
         ("geography", "פיזור גיאוגרפי", "לאן הולך הכסף?"),
         ("central", "השאלה המרכזית", "מדיניות או נזק?")]

ABOUT_DATA = f"""
- **כסף רק מ-1999.** לפני 1999 כמעט אין פרויקטים במאגר ה-PA, ולכן הנזק המוערך והמימון מוצגים מ-1999. מספר ההכרזות מוצג מ-1953.
- **מ-2024 המימון חלקי.** האסונות האלה עדיין מקבלים התחייבויות, והסכומים שלהם יגדלו. 2026 היא שנה חלקית (הנתונים נמשכו בנובמבר 2026).
- **אינפלציה.** כברירת מחדל הסכומים מותאמים לאינפלציה (מחירי {C.CPI_BASE_YEAR}): כל שנה מוכפלת ביחס בין מדד המחירים לצרכן (CPI-U, ממוצע שנתי, הלשכה האמריקאית לסטטיסטיקה של העבודה) בשנת {C.CPI_BASE_YEAR} לבין המדד בשנת ההכרזה. המתג בסרגל הצד מחזיר לדולרים נומינליים. ל-2026 משמש ממוצע ינואר–נובמבר.
- **Statewide:** 50.7% מעלות השיקום (בדולרים נומינליים) שייכים לפרויקטים ברמת המדינה כולה. הם נספרים במדינה ובסיכומים, וגם במפה.
- **קורונה** מוסתרת כברירת מחדל: 31% מכלל עלות השיקום (בדולרים נומינליים), כולה בהכרזות של 2020.
- **הכרזה** נספרת פעם אחת, גם אם כללה מחוזות רבים.
"""


def render_banner(pages, current):
    """The dark band at the top of every page: the page menu and the page title."""
    with st.container(key=C.BANNER_KEY):
        render_nav(pages, current)
        name = current.url_path
        if name in C.PAGE_TITLES:
            st.header(C.PAGE_TITLES[name], anchor=name.replace("_", "-"))
        else:
            st.title("אסונות בארה״ב והתגובה הפדרלית, 1953–⁠2026")  # word joiner: never wrap inside the range


def render_header():
    st.markdown(
        "הדוח בוחן את אסונות הטבע והחירום בארה״ב דרך שני מאגרים של FEMA (אתר OpenFEMA): כל הכרזות האסון מאז 1953, "
        "ופרויקטי השיקום של תשתיות ציבוריות מאז 1999. **נזק מוערך** הוא עלות השיקום, **ומימון פדרלי** הוא החלק "
        "שהממשל התחייב לשלם.\n\n"
        "**השאלה המרכזית:** האם הזינוק במספר הכרזות האסון מאז 1953 משקף עלייה בנזק המוערך לתשתיות הציבוריות "
        "ובמימון הפדרלי, או שינוי במדיניות ההכרזה והמימון?")


def state_to_params(s):
    """The sidebar filters as URL query parameters, only those off their default: a refresh or a shared link keeps them."""
    p = {}
    if tuple(s["year_range"]) != tuple(C.DEFAULT_YEARS):
        p["years"] = "-".join(str(y) for y in s["year_range"])
    if s["include_covid"]:
        p["covid"] = "1"
    if not s["real_dollars"]:
        p["nominal"] = "1"
    for key in ("decl_types", "groups"):
        if list(s[key]) != list(DEFAULTS[key]):
            p[key] = ",".join(s[key])
    return p


def params_to_state(p):
    """Inverse of state_to_params. The URL comes from outside: a malformed value is dropped and its default stays."""
    out = {}
    try:
        y0, y1 = (int(v) for v in p.get("years", "").split("-"))
        if C.FIRST_YEAR <= y0 <= y1 <= C.LAST_YEAR:
            out["year_range"] = (y0, y1)
    except ValueError:
        pass
    if p.get("covid") == "1":
        out["include_covid"] = True
    if p.get("nominal") == "1":
        out["real_dollars"] = False
    for key, valid in (("decl_types", C.DECL_TYPES), ("groups", C.FILTER_GROUPS)):
        if key in p:
            out[key] = [v for v in valid if v in p[key].split(",")]
    return out


def reset_filters():
    """on_click of the reset button (runs before the rerun): every default back, map focus cleared."""
    for key, value in DEFAULTS.items():
        st.session_state[key] = copy(value)


def _keep_order(key):
    """on_change of a type filter: a type removed and added again goes back to its place, not to the end."""
    st.session_state[key] = [v for v in ORDERED[key] if v in st.session_state[key]]


def _on_nav():
    """on_click of a page pill: remember the page; main() switches to it (st.switch_page is a no-op in a callback)."""
    st.session_state[NAV_TARGET] = st.session_state[NAV_KEY]


def render_nav(pages, current):
    """The page menu: one row of rounded pills above the page, the open page selected."""
    st.session_state[NAV_KEY] = current.title   # a click elsewhere, a link or the browser's back button moved the page
    icons = {p.title: f":material/counter_{i}: " for i, p in enumerate(pages) if i}   # the opening page has no number
    st.pills("עמודים", [p.title for p in pages], format_func=lambda t: icons.get(t, "") + t, key=NAV_KEY, on_change=_on_nav, label_visibility="collapsed",
             width="stretch")   # full row, so the rtl CSS puts the pills on the right


def keep_widget_state():
    """Set every filter and page widget again, so Streamlit keeps it although this run may not draw it. Must run before
    st.switch_page: that ends the run before the sidebar is drawn, which used to reset all the filters."""
    for key in [*DEFAULTS, *PAGE_WIDGETS]:
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]


def sidebar_filters():
    """The global filters under their contract keys. None, after a warning, when no type or no group is chosen."""
    url = params_to_state(st.query_params)  # read once per session: a refresh or a shared link
    for key, value in DEFAULTS.items():
        if key not in st.session_state:  # widgets get no value=, so callbacks and reset may set their state
            st.session_state[key] = copy(url.get(key, value))
    with st.sidebar:
        st.header("מסננים")
        st.caption("חלים על כל הגרפים בכל העמודים.")
        years = st.slider(
            "טווח שנים", C.FIRST_YEAR, C.LAST_YEAR, key="year_range",
            help="השנים שמוצגות בכל הגרפים: ציר הזמן מתמקד בטווח שנבחר. "
                 "אפשר גם לגרור מלבן על ציר הזמן בחלק המגמות. נתוני הכסף מתחילים ב-1999.")
        real = st.toggle(
            f"כולל התאמה לאינפלציה (מחירי {C.CPI_BASE_YEAR})", key="real_dollars",
            help=f"מתרגם כל סכום למחירי {C.CPI_BASE_YEAR} לפי מדד המחירים לצרכן (CPI-U) של שנת ההכרזה, "
                 "כדי שעלייה בנזק המוערך לא תשקף רק עליית מחירים. כבוי: דולרים נומינליים. החלק הפדרלי בכל שנה לא משתנה; בסיכום של כמה שנים הוא זז מעט, כי שנים מוקדמות מקבלות משקל גדול יותר.")
        covid = st.toggle(
            "כולל הכרזות קורונה", key="include_covid",
            help="167 הכרזות הקורונה (2020–2021) אחראיות ל-31% מכלל עלות השיקום (בדולרים נומינליים). כברירת מחדל הן מוסתרות, "
                 "כדי שלא יסתירו את שאר האסונות.")
        types = st.pills(
            "סוג הכרזה", C.DECL_TYPES, selection_mode="multi", key="decl_types", format_func=C.DECL_LABELS.get,
            on_change=_keep_order, args=("decl_types",),
            help="לחיצה מסירה או מחזירה סוג. DR: אסון גדול, פותח את כל תוכניות הסיוע. EM: חירום, סיוע מוגבל (בעיקר פינוי פסולת ופעולות חירום). "
                 "FM: סיוע בכיבוי שריפה, בלי כסף PA, ולכן אינו משנה את גרפי הכסף.")
        groups = st.pills(
            "סוג אסון", C.FILTER_GROUPS, selection_mode="multi", key="groups", format_func=C.GROUP_LABELS.get,
            on_change=_keep_order, args=("groups",),
            help="לחיצה מסירה או מחזירה סוג. סוגי האירוע של FEMA (incidentType) מקובצים לקבוצות. את הקורונה מציגים או מסתירים "
                 "במתג 'כולל הכרזות קורונה'.")
        st.button("איפוס מסננים", key="reset_filters", on_click=reset_filters, use_container_width=True,
                  help="חזרה לברירות המחדל (1999–2023, דולרים מתואמים, בלי קורונה, כל הסוגים) ואיפוס המדינה שנבחרה במפה.")
        with st.expander("על הנתונים"):
            st.markdown(ABOUT_DATA)
    params = state_to_params(st.session_state)
    if dict(st.query_params) != params:
        st.query_params.from_dict(params)
    if not types or not groups:
        st.warning("בחרו בסרגל הצד לפחות סוג הכרזה אחד וסוג אסון אחד כדי להציג את הגרפים.")
        return None
    return Filters(years=tuple(years), include_covid=covid, real_dollars=real,  # canonical order whatever the click order
                   decl_types=tuple(d for d in C.DECL_TYPES if d in types),
                   groups=tuple(g for g in C.GROUP_ORDER if g in groups or g == C.COVID_GROUP))   # include_covid decides on it


def _selection_text(f):
    """The active filters in words, shown under the KPIs (the sidebar may be collapsed)."""
    y0, y1 = f.years
    return "הבחירה: " + " · ".join([
        f"{y0}–{y1}" if y0 < y1 else str(y0),
        "כל סוגי ההכרזות" if len(f.decl_types) == len(C.DECL_TYPES) else "הכרזות " + ", ".join(f.decl_types),
        "כל סוגי האסון" if len(f.groups) == len(C.GROUP_ORDER) else ", ".join(C.GROUP_LABELS[g] for g in f.groups if g != C.COVID_GROUP),
        "כולל קורונה" if f.include_covid else "בלי קורונה",
        f"מחירי {C.CPI_BASE_YEAR}, כולל אינפלציה" if f.real_dollars else "דולרים נומינליים"])


def render_kpis(t, f):
    """Four headline tiles for the selection, then the selection in words and its caveats."""
    k = kpis(t, f)
    star = " *" if k["includes_incomplete_years"] else ""
    money = k["damage"] > 0
    tiles = [
        ("הכרזות", f"{k['n_declarations']:,}",
         "הכרזות האסון בבחירה. כל הכרזה נספרת פעם אחת, גם אם כללה מחוזות רבים."),
        ("נזק מוערך (עלות שיקום)" + star, C.fmt_money(k["damage"]) if money else "—",
         "סכום העלות המוערכת של פרויקטי השיקום (projectAmount), כולל פרויקטים ברמת Statewide."),
        ("מימון פדרלי" + star, C.fmt_money(k["federal"]) if money else "—",
         "הסכום שהממשל הפדרלי התחייב לשלם לפרויקטים (federalShareObligated)."),
        ("שיעור המימון הפדרלי" + star, "—" if k["federal_share"] != k["federal_share"] else f"{k['federal_share']:.0%}",
         "מימון פדרלי חלקי הנזק המוערך: איזה חלק מעלות השיקום מממן הממשל הפדרלי."),
    ]
    for col, (label, value, help_text) in zip(st.columns(4)[::-1], tiles):  # first tile on the right (RTL)
        col.metric(label, value, help=help_text)
    notes = [_selection_text(f)]
    if f.years[0] < C.MONEY_FROM and money:  # without money the note below already names 1999
        notes.append("הסכומים מתחילים ב-1999: לפני כן כמעט אין נתוני כסף.")
    if k["includes_incomplete_years"]:
        notes.append("\\* הטווח כולל שנים מ-2024 ואילך: המימון עבורן עדיין לא הושלם, ו-2026 היא שנה חלקית.")
    if k["n_declarations"] and not money:
        notes.append("אין נתוני מימון לבחירה הזו (להכרזות FM אין כסף PA, ונתוני הכסף מתחילים ב-1999).")
    st.caption("  \n".join(notes))
    if not k["n_declarations"]:
        st.info("אין הכרזות שמתאימות לבחירה. נסו להרחיב את טווח השנים או את סוגי האסון.")


def render_footer():
    st.caption(
        "מקורות: [Disaster Declarations Summaries v2](https://www.fema.gov/openfema-data-page/disaster-declarations-summaries-v2) "
        "ו-[Public Assistance Funded Projects Details v2](https://www.fema.gov/openfema-data-page/public-assistance-funded-projects-details-v2) "
        "מאתר OpenFEMA, נמשכו בנובמבר 2026. מדד המחירים לצרכן: CPI-U, U.S. Bureau of Labor Statistics. "
        "תוצאות הבחירות לנשיאות: [National Archives](https://www.archives.gov/electoral-college/results).  \n"
        "פרויקט בקורס ויזואליזציה של מידע, סמסטר א׳ תשפ״ז.")


def render_links(pages):
    """The opening page's jump list: the question each page answers and its finding, under a link to it."""
    for col, page, (name, _, question) in zip(st.columns(4)[::-1], pages, PAGES):  # first page on the right (RTL)
        with col.container(border=True):
            st.page_link(page, query_params=state_to_params(st.session_state))
            finding = C.CARDS[name].replace("–", "–\u2060")  # word joiner: never wrap inside a range
            st.markdown(f"**{question}**\n\n{finding}")


def main():
    st.set_page_config(page_title="אסונות בארה״ב והתגובה הפדרלית", layout="wide",
                       initial_sidebar_state="expanded")
    st.markdown(C.RTL_CSS, unsafe_allow_html=True)
    if (st.context.locale or "").startswith(("he", "ar", "fa", "ur")):  # the browser's language, not the page's
        st.markdown(C.RTL_BROWSER_CSS, unsafe_allow_html=True)

    def home():
        # one text colour on the opening page: captions are gray by default
        st.markdown(f"<style>[data-testid='stCaptionContainer'] {{color: {C.INK}; opacity: 1;}}</style>", unsafe_allow_html=True)
        render_header()
        st.markdown(C.ANSWER)
        st.caption(f"הסכומים והממצאים שבכרטיסים הם ל-1999–2023, מותאמים לאינפלציה (מחירי {C.CPI_BASE_YEAR}) ובלי קורונה.")
        if f is not None:
            render_kpis(t, f)
        render_links(view_pages)

    def view_page(name):
        def page():
            if f is not None:
                import_module(f"dashboard.views.{name}").render(t, f)
        return page

    view_pages = [st.Page(view_page(name), title=title, icon=f":material/counter_{i}:", url_path=name)
                  for i, (name, title, _) in enumerate(PAGES, 1)]
    pages = [st.Page(home, title="עמוד פתיחה", icon=":material/home:", default=True), *view_pages]
    current = st.navigation(pages, position="hidden")   # the menu is the row of pills, not the sidebar
    keep_widget_state()
    target = st.session_state.pop(NAV_TARGET, None)
    if target and target != current.title:
        st.switch_page(next(p for p in pages if p.title == target),   # the filters go along: a URL changed after the
                       query_params=state_to_params(st.session_state))   # switch would trap the browser's back button
    render_banner(pages, current)
    f = sidebar_filters()  # here and not inside a page, so the filters keep their values on every page
    if f is not None:
        with st.spinner("טוען נתונים…"):
            t = load_tables()
    current.run()
    st.divider()
    render_footer()


if __name__ == "__main__":  # streamlit run executes this file as __main__
    main()
