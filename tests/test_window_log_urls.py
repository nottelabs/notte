"""The window's messages show a page URL through `BrowserWindow.log_url`, which a session with a vault masks."""

import re
from pathlib import Path

import notte_browser.window

# a page's (or tab's, or request's) URL interpolated as it is: `{self.page.url}`, `{tab.url}`
RAW_URL = re.compile(r"\{[\w.]*\.url\}")


def test_window_messages_show_page_urls_through_log_url() -> None:
    source = Path(notte_browser.window.__file__).read_text()

    assert RAW_URL.findall(source) == []
