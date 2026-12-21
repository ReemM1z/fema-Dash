"""Shared by the tests that run the whole app."""
import pytest
from streamlit import util
from streamlit.testing.v1 import element_tree


@pytest.fixture
def open_page():
    """open_page(at, "trends") runs the app on that menu page; "home" is the opening page."""
    page_hash = getattr(util, "calc_hash", None) or util.calc_md5  # renamed in newer Streamlit

    def run(at, url):
        at._page_hash = page_hash(url)  # AppTest.switch_page knows only file pages; ours are functions
        return at.run()
    return run


def _button_group_indices(self):
    """AppTest reads a single-select st.pills (the page menu) as a list and splits its string value into letters."""
    value = self.value
    value = [] if value is None else [value] if isinstance(value, str) else value
    return [self.options.index(self.format_func(v)) for v in value]


element_tree.ButtonGroup.indices = property(_button_group_indices)
