"""goto() scheme handling: file:// rejected by default, others pass through (issue #1757, PR #1768).

Security: GotoAction URLs are agent-steered by untrusted remote content, and the
browser may run on shared/cloud infrastructure. A ``file://`` goto must never read
host files by default; there is no local/standalone opt-in seam in the session or
window config today, so the safe default (reject, as pre-fix for non-http schemes)
is preserved. http/https/data/about/blob passthrough and bare-host https prepend
are unchanged.
"""

import pytest
import pytest_asyncio
from notte_browser.errors import InvalidURLError
from notte_browser.session import NotteSession
from notte_core.url import is_valid_url

import notte


@pytest_asyncio.fixture(loop_scope="function")
async def session() -> NotteSession:
    async with notte.Session(headless=True) as s:
        yield s


@pytest.mark.asyncio
async def test_goto_rejects_file_url_by_default(session: NotteSession, tmp_path) -> None:
    page_file = tmp_path / "secret.html"
    page_file.write_text("<title>secret</title><p>SECRET-MARKER-1768</p>")
    uri = page_file.as_uri()
    with pytest.raises(InvalidURLError):
        await session.window.goto(uri)
    assert session.window.page.url != uri
    assert "SECRET-MARKER-1768" not in await session.window.page.content()


@pytest.mark.asyncio
async def test_goto_file_url_variants_never_load_as_file(session: NotteSession, tmp_path, monkeypatch) -> None:
    page_file = tmp_path / "secret.html"
    page_file.write_text("<p>SECRET-MARKER-1768</p>")
    uri = page_file.as_uri()

    class _Boom(Exception):
        pass

    attempted: list[str] = []

    async def _capture(**kwargs):
        attempted.append(kwargs["url"])
        raise _Boom(kwargs["url"])

    monkeypatch.setattr(session.window, "goto_and_wait", _capture)
    # file:/// rejected outright by validation; file:/ (one slash) is not a
    # "://" URL, so it takes the bare-input path and is https-prefixed.
    # Neither may reach the browser as a file: URL.
    for variant, expected_attempt in (
        (uri, None),
        ("FILE://" + uri.removeprefix("file://"), None),
        ("file:" + uri.removeprefix("file://"), "https://"),
    ):
        attempted.clear()
        with pytest.raises((InvalidURLError, _Boom)):
            await session.window.goto(variant)
        for url in attempted:
            assert not url.lower().startswith("file:")
        if expected_attempt is not None:
            assert attempted and attempted[0].startswith(expected_attempt)


@pytest.mark.asyncio
async def test_goto_data_url(session: NotteSession) -> None:
    url = "data:text/html,<title>data</title><p>hi</p>"
    await session.window.goto(url)
    assert session.window.page.url == url


def test_is_valid_url_schemes() -> None:
    # file: is a local-filesystem scheme: never valid for (untrusted) goto input.
    assert not is_valid_url("file:///tmp/x.html", check_reachability=False)
    assert not is_valid_url("FILE:///etc/passwd", check_reachability=False)
    assert is_valid_url("data:text/html,hi", check_reachability=False)
    assert is_valid_url("about:blank", check_reachability=False)
    assert is_valid_url("blob:https://example.com/1234abcd", check_reachability=False)
    assert is_valid_url("https://example.com", check_reachability=False)
    assert not is_valid_url("javascript:alert(1)", check_reachability=False)


@pytest.mark.asyncio
async def test_goto_blob_url_passes_through_unchanged(session: NotteSession, monkeypatch) -> None:
    # window passthrough and is_valid_url must agree on blob: (no InvalidURLError).
    class _Boom(Exception):
        pass

    async def _capture(**kwargs):
        raise _Boom(kwargs["url"])

    monkeypatch.setattr(session.window, "goto_and_wait", _capture)
    url = "blob:https://example.com/1234abcd"
    with pytest.raises(_Boom) as exc:
        await session.window.goto(url)
    assert str(exc.value) == url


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
