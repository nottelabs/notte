"""Text from a page or an exception reaches the log as text, never as a loguru format string.

Loguru runs `str.format` on a message whenever the call passes any other argument, so a
message that already holds outside text must not be passed with arguments.
"""

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import notte_browser.errors as errors_module
import pytest
from notte_browser.errors import capture_playwright_errors
from notte_browser.session import NotteSession
from notte_core.config import config
from notte_core.errors import NotteBaseError
from notte_core.logging import logger
from notte_core.observation import ExecutionResult

# Text that str.format reads as replacement fields, each in another form.
FORMAT_TEXTS = [
    "{'tabindex': '0', 'data-x': '1'}",
    "{}",
    "{0}",
    "{",
    "}",
    "{x.__class__}",
    "{x[0]}",
    "{exc_info}",
    "{exc_info.__class__.__mro__}",
    "{:>99999999}",
]


@pytest.fixture
def captured() -> Iterator[list[str]]:
    records: list[str] = []
    handler_id = logger.add(lambda message: records.append(str(message)), level="TRACE", format="{message}")
    try:
        yield records
    finally:
        logger.remove(handler_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("verbose", [False, True])
@pytest.mark.parametrize("text", FORMAT_TEXTS)
async def test_unexpected_error_text_is_logged_as_text(
    text: str, verbose: bool, captured: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(errors_module, "config", config.model_copy(update={"verbose": verbose}))

    @capture_playwright_errors()
    async def fails() -> None:
        raise ValueError(f"No tag_name found for element with attributes: {text}")

    with pytest.raises(NotteBaseError) as raised:
        await fails()

    assert text in raised.value.dev_message
    logged = "\n".join(captured)
    assert f"No tag_name found for element with attributes: {text}" in logged
    # No traceback in either mode: loguru would print frame variables, such as an action's secrets.
    assert "Traceback" not in logged


PAGE = b"<html><body><p>not a file</p></body></html>"


@pytest.fixture
def server_url() -> Iterator[str]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(PAGE)))
            self.end_headers()
            _ = self.wfile.write(PAGE)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.mark.asyncio
async def test_page_url_with_braces_fails_the_action_instead_of_the_logger(server_url: str, tmp_path: Path) -> None:
    storage = MagicMock()
    storage.download_dir = str(tmp_path)
    storage.is_remote = False
    storage.captures_browser_downloads = False
    storage.set_file = AsyncMock(return_value=True)
    # The page's own URL ends up in the error: download_file on `body` refuses an HTML page.
    url = f"{server_url}/page?x={{braces}}&y={{0}}"

    async with NotteSession(headless=True, storage=storage) as session:
        _ = await session.aexecute(type="goto", url=url)
        result = await session.aexecute(type="download_file", selector="body", raise_on_failure=False)

    assert isinstance(result, ExecutionResult)
    assert result.success is False
    assert "{braces}" in result.message
