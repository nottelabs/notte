"""goto() must not mangle non-http(s) scheme URLs (issue #1757)."""

import pytest
import pytest_asyncio
from notte_browser.session import NotteSession
from notte_core.url import is_valid_url

import notte


@pytest_asyncio.fixture(loop_scope="function")
async def session() -> NotteSession:
    async with notte.Session(headless=True) as s:
        yield s


@pytest.mark.asyncio
async def test_goto_opens_local_file_url(session: NotteSession, tmp_path) -> None:
    page_file = tmp_path / "report.html"
    page_file.write_text("<title>local</title><p>hi</p>")
    uri = page_file.as_uri()
    await session.window.goto(uri)
    assert session.window.page.url == uri


@pytest.mark.asyncio
async def test_goto_data_url(session: NotteSession) -> None:
    url = "data:text/html,<title>data</title><p>hi</p>"
    await session.window.goto(url)
    assert session.window.page.url == url


def test_is_valid_url_schemes() -> None:
    assert is_valid_url("file:///tmp/x.html", check_reachability=False)
    assert is_valid_url("data:text/html,hi", check_reachability=False)
    assert is_valid_url("https://example.com", check_reachability=False)
    assert not is_valid_url("javascript:alert(1)", check_reachability=False)


@pytest.mark.asyncio
async def test_goto_bare_host_with_port_gets_https(session: NotteSession, monkeypatch) -> None:
    # Regression guard (adversary): urlsplit("localhost:PORT").scheme == "localhost"
    # must not suppress the https prepend. Load will fail offline, but the
    # attempted URL must be https://localhost:PORT (no InvalidURLError).
    class _Boom(Exception):
        pass

    async def _fail(**kwargs):
        raise _Boom(kwargs["url"])

    monkeypatch.setattr(session.window, "goto_and_wait", _fail)
    with pytest.raises(_Boom) as exc:
        await session.window.goto("localhost:9/product")
    assert str(exc.value) == "https://localhost:9/product"
