"""Shared by the tests that run the whole app."""
import pytest
from streamlit import util


@pytest.fixture
def open_page():
    """open_page(at, "trends") runs the app on that menu page; "home" is the opening page."""
    page_hash = getattr(util, "calc_hash", None) or util.calc_md5  # renamed in newer Streamlit

    def run(at, url):
        at._page_hash = page_hash(url)  # AppTest.switch_page knows only file pages; ours are functions
        return at.run()
    return run
