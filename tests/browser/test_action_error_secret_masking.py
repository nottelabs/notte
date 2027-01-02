"""What a failed action, scrape or observation says leaves the session with the vault's secrets masked.

A page that received a vault secret can copy it into its own URL (or into an element Playwright quotes in its
errors). Action failures name the page URL, so without masking the next failed action would carry the secret into
the returned result, its exception, the raised error, the trajectory and the logs. Masking happens once, where the
session builds what it returns (`NotteSession._aexecute_impl`), so an error built anywhere below it is covered.
"""

from __future__ import annotations

import datetime as dt
import html
import re
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from urllib.parse import quote, quote_plus

import pytest
from loguru import logger
from notte_browser import errors as errors_module
from notte_browser import execution
from notte_browser import session as session_module
from notte_browser.driver import Error as PlaywrightError
from notte_browser.errors import EmptyPageContentError, capture_playwright_errors
from notte_browser.session import LocalActDriver, NotteSession
from notte_core.actions import BaseAction, FillAction, WaitAction
from notte_core.actions.typedicts import WaitActionDict
from notte_core.config import config
from notte_core.credentials import PASSWORD
from notte_core.data import DataSpace, StructuredData
from notte_core.errors import ActionExecutionError, NotteBaseError, ScrapeFailedError
from notte_core.observation import ExecutionResult
from notte_core.trajectory import Trajectory, TrajectoryHoldee
from patchright.async_api import Route
from pydantic import TypeAdapter
from typing_extensions import Unpack, override

from tests.mock.mock_vault import MockVault

ORIGIN = "http://127.0.0.1:8101/"
# one secret the URL keeps as it is, one encodeURIComponent quotes
SECRETS = ["LeakTest-Pass-987!", "p@ss w0rd/#&+ok"]  # pragma: allowlist secret
PLACEHOLDER = "[vault-secret]"

LOGIN = """<body>
<input id="user" type="text" placeholder="Username">
<input id="pw" type="password" placeholder="Password"
       oninput="history.replaceState(null, '', '/?leak=' + encodeURIComponent(this.value))">
<input id="stubborn" type="text" placeholder="Code" oninput="this.value = ''">
</body>"""


@contextmanager
def capture_logs() -> Iterator[list[str]]:
    records: list[str] = []
    handler_id = logger.add(lambda message: records.append(str(message)), level="TRACE", format="{message}")
    try:
        yield records
    finally:
        logger.remove(handler_id)


# the observation's and the browser window's own log lines (the page observed, a screenshot taken) are masked with
# the observation itself, not by the action: left out here
_OBSERVATION_LOGS = ("🧿 observing page ", "Playwright screenshot for ", "CDP screenshot ")


def action_logs(logs: list[str]) -> list[str]:
    return [line for line in logs if not line.startswith(_OBSERVATION_LOGS)]


def spellings(secret: str) -> tuple[str, ...]:
    """The secret as typed and as a page or a test put it in a URL."""
    return tuple(dict.fromkeys((secret, quote(secret, safe="!'()*"), quote(secret, safe=""))))


def error_texts(error: BaseException | None) -> list[str]:
    """Every text of `error` and of each error it was raised from or during (shown or not: both stay readable)."""
    texts: list[str] = []
    seen: set[int] = set()
    pending = [error]
    while pending:
        current = pending.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        texts += [str(current), repr(current), *(note for note in getattr(current, "__notes__", ()))]
        if isinstance(current, NotteBaseError):
            texts += [current.dev_message, current.user_message, current.agent_message]
        pending += [current.__cause__, current.__context__]
    return texts


def result_texts(result: ExecutionResult) -> list[str]:
    return [result.message, *error_texts(result.exception), result.model_dump_json()]


def assert_masked(texts: list[str], secret: str) -> None:
    for text in texts:
        for spelling in spellings(secret):
            assert spelling not in text, f"secret leaked: {text!r}"


async def _serve(route: Route) -> None:
    if route.request.url.split("?")[0] == ORIGIN:
        await route.fulfill(body=LOGIN, content_type="text/html")
    else:
        await route.abort()


def _node_id(session: NotteSession, id_name: str) -> str:
    assert session.snapshot is not None
    for node in session.snapshot.interaction_nodes():
        if node.attributes is not None and node.attributes.id_name == id_name and node.id is not None:
            return node.id
    raise AssertionError(f"no element #{id_name}")


async def _fill_secret_into_url(session: NotteSession, secret: str) -> None:
    """The vault fills the password; the page copies it into its URL."""
    await session.window.page.route("**/*", _serve)
    _ = await session.window.page.goto(ORIGIN, wait_until="load")
    _ = await session.aobserve()
    filled = await session.aexecute(FillAction(id=_node_id(session, "pw"), value=PASSWORD), raise_on_failure=False)
    assert filled.success, filled.message
    assert quote(secret, safe="!'()*") in session.window.page.url
    _ = await session.aobserve()


@pytest.fixture(autouse=True)
def verbose(monkeypatch: pytest.MonkeyPatch) -> None:
    # the session and the Playwright error wrapper log each failure in full only when verbose
    verbose_config = config.model_copy(update={"verbose": True})
    for module in (session_module, errors_module):
        monkeypatch.setattr(module, "config", verbose_config)


@pytest.mark.asyncio
@pytest.mark.parametrize("secret", SECRETS)
async def test_a_failed_fill_does_not_return_the_secret_the_page_put_in_its_url(secret: str) -> None:
    vault = MockVault({ORIGIN: {"username": "cooljohnny1567", "password": secret}})
    with capture_logs() as logs:
        async with NotteSession(headless=True, vault=vault) as session:
            await _fill_secret_into_url(session, secret)

            # a fill the field refuses fails naming the page URL (`TextNotKeptError`)
            action = FillAction(id=_node_id(session, "stubborn"), value="123456")
            result = await session.aexecute(action, raise_on_failure=False)
            assert not result.success
            assert isinstance(result.exception, ActionExecutionError)
            assert "?leak=" in result.message  # the URL is still named, with the secret masked
            assert_masked(result_texts(result), secret)
            assert_masked([step.model_dump_json() for step in session.trajectory.execution_results()], secret)

            # the error raised to the caller is masked the same way
            with pytest.raises(ActionExecutionError) as raised:
                _ = await session.aexecute(action, raise_on_failure=True)
            assert_masked(error_texts(raised.value), secret)

            # also once the vault is detached: the page still holds what the vault typed
            session.vault = None
            result = await session.aexecute(action, raise_on_failure=False)
            assert not result.success
            assert_masked(result_texts(result), secret)
    assert_masked(action_logs(logs), secret)


def _session_with_secret(monkeypatch: pytest.MonkeyPatch, secret: str, placeholder: str = PLACEHOLDER) -> NotteSession:
    vault = MockVault()
    monkeypatch.setattr(vault, "get_replacement_map", lambda: {secret: placeholder})
    return NotteSession(headless=True, vault=vault)


@capture_playwright_errors()
async def _playwright_failure(secret: str) -> bool:
    raise PlaywrightError(f'<div title="{secret}"> intercepts pointer events')


async def _raises_action_error(secret: str) -> bool:
    raise ActionExecutionError("click", f"https://example.com/{quote(secret, safe='')}", reason="covered")


async def _raises_with_cause(secret: str) -> bool:
    return await _playwright_failure(secret)


async def _raises_noted(secret: str) -> bool:
    error = ActionExecutionError("click", "https://example.com/", reason="covered")
    error.add_note(f"dismissed a dialog saying {secret}")
    raise error


async def _raises_unmaskable(secret: str) -> bool:
    # pydantic writes its message itself: it cannot be masked in place
    _ = TypeAdapter(int).validate_python(secret)
    return True


@pytest.mark.asyncio
@pytest.mark.parametrize("secret", SECRETS)
@pytest.mark.parametrize("failure", [_raises_action_error, _raises_with_cause, _raises_noted, _raises_unmaskable])
async def test_every_failure_text_an_action_returns_is_masked(
    monkeypatch: pytest.MonkeyPatch, secret: str, failure: Callable[[str], Awaitable[bool]]
) -> None:
    """Whatever builds the error below the session: a new call site naming the page is masked all the same."""

    async def failing_execute(*args, **kwargs) -> bool:
        return await failure(secret)

    monkeypatch.setattr(execution, "execute", failing_execute)
    with capture_logs() as logs:
        async with _session_with_secret(monkeypatch, secret) as session:
            result = await session.aexecute(WaitAction(time_ms=1), raise_on_failure=False)
            assert not result.success
            assert result.exception is not None
            assert PLACEHOLDER in " ".join(result_texts(result))
            assert_masked(result_texts(result), secret)
            with pytest.raises(Exception) as raised:
                _ = await session.aexecute(WaitAction(time_ms=1), raise_on_failure=True)
            assert_masked(error_texts(raised.value), secret)
    assert_masked(action_logs(logs), secret)


@pytest.mark.asyncio
@pytest.mark.parametrize("secret", SECRETS)
async def test_an_action_failing_without_an_error_names_the_page_masked(
    monkeypatch: pytest.MonkeyPatch, secret: str
) -> None:
    """An action that reports failure by returning False gets an error naming the page URL (synthesized)."""

    async def returns_false(*args, **kwargs) -> bool:
        return False

    async with _session_with_secret(monkeypatch, secret) as session:
        await session.window.page.route("**/*", _serve)
        _ = await session.window.page.goto(f"{ORIGIN}?leak={quote(secret, safe='')}", wait_until="load")
        monkeypatch.setattr(execution, "execute", returns_false)
        result = await session.aexecute(WaitAction(time_ms=1), raise_on_failure=False)
        assert isinstance(result.exception, ActionExecutionError)
        assert PLACEHOLDER in result.exception.dev_message
        assert_masked(result_texts(result), secret)


@pytest.mark.asyncio
@pytest.mark.parametrize("secret", SECRETS)
async def test_a_failed_observation_or_scrape_is_masked(monkeypatch: pytest.MonkeyPatch, secret: str) -> None:
    url = f"https://example.com/?leak={quote(secret, safe='')}"

    async with _session_with_secret(monkeypatch, secret) as session:
        await session.window.page.route("**/*", _serve)
        _ = await session.window.page.goto(ORIGIN, wait_until="load")

        async def empty_snapshot(*args, **kwargs):
            raise EmptyPageContentError(url=url, nb_retries=3)

        monkeypatch.setattr(session.window, "snapshot", empty_snapshot)
        with pytest.raises(EmptyPageContentError) as raised:
            _ = await session.aobserve()
        assert_masked(error_texts(raised.value), secret)

        async def failing_scrape(*args, **kwargs):
            raise EmptyPageContentError(url=url, nb_retries=3)

        monkeypatch.setattr("notte_browser.session.scrape_page", failing_scrape)
        answer = await session.ascrape(raise_on_failure=False)
        assert isinstance(answer, str)
        assert_masked([answer], secret)
        assert_masked([step.model_dump_json() for step in session.trajectory.execution_results()], secret)
        with pytest.raises(EmptyPageContentError) as raised:
            _ = await session.ascrape(raise_on_failure=True)
        assert_masked(error_texts(raised.value), secret)


def _lower_escapes(text: str) -> str:
    return re.sub(r"%[0-9A-F]{2}", lambda found: found[0].lower(), text)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "spell",
    [
        lambda secret: quote_plus(secret),  # a submitted form, `URLSearchParams`
        lambda secret: _lower_escapes(quote(secret, safe="")),
        lambda secret: html.escape(secret),
        lambda secret: quote(html.escape(secret), safe=""),
    ],
    ids=["form-encoded", "lower-case-escapes", "html-escaped", "html-escaped-then-quoted"],
)
async def test_the_secret_is_masked_in_each_spelling_a_page_writes_it(
    monkeypatch: pytest.MonkeyPatch, spell: Callable[[str], str]
) -> None:
    secret = SECRETS[1]
    written = spell(secret)
    assert written != secret

    async def failing_execute(*args, **kwargs) -> bool:
        raise ActionExecutionError("click", f"https://example.com/?leak={written}", reason="covered")

    monkeypatch.setattr(execution, "execute", failing_execute)
    async with _session_with_secret(monkeypatch, secret) as session:
        result = await session.aexecute(WaitAction(time_ms=1), raise_on_failure=False)
    texts = result_texts(result)
    assert PLACEHOLDER in result.message
    for text in texts:
        assert written not in text and secret not in text, f"secret leaked: {text!r}"


@pytest.mark.asyncio
async def test_a_result_a_subclass_builds_is_masked(monkeypatch: pytest.MonkeyPatch) -> None:
    """A session subclass that builds some results itself (a download, a tool) returns them masked too."""
    secret = SECRETS[1]
    url = f"https://example.com/?leak={quote(secret, safe='')}"

    class OwnResults(NotteSession):
        @override
        async def _aexecute_impl(
            self,
            action: BaseAction | None = None,
            *,
            raise_on_failure: bool | None = None,
            **kwargs: Unpack[WaitActionDict],
        ) -> ExecutionResult:
            error = ActionExecutionError("download_file", url, reason="the server refused it")
            result = ExecutionResult(
                action=WaitAction(time_ms=1),
                success=False,
                message=error.dev_message,
                exception=error,
                started_at=dt.datetime.now(),
                ended_at=dt.datetime.now(),
            )
            await self.trajectory.append(result)
            return result

    vault = MockVault()
    monkeypatch.setattr(vault, "get_replacement_map", lambda: {secret: PLACEHOLDER})
    async with OwnResults(headless=True, vault=vault) as session:
        result = await session.aexecute(WaitAction(time_ms=1), raise_on_failure=False)
        assert PLACEHOLDER in result.message
        assert_masked(result_texts(result), secret)
        assert_masked([step.model_dump_json() for step in session.trajectory.execution_results()], secret)


@pytest.mark.asyncio
async def test_trajectory_callbacks_read_results_masked(monkeypatch: pytest.MonkeyPatch) -> None:
    """A callback reads a result before `aexecute` returns it: also one a subclass records itself, also on a
    trajectory assigned to the session later."""
    secret = SECRETS[1]
    url = f"https://example.com/?leak={quote(secret, safe='')}"

    class OwnResults(NotteSession):
        @override
        async def _aexecute_impl(
            self,
            action: BaseAction | None = None,
            *,
            raise_on_failure: bool | None = None,
            **kwargs: Unpack[WaitActionDict],
        ) -> ExecutionResult:
            error = ActionExecutionError("download_file", url, reason="the server refused it")
            result = ExecutionResult(
                action=WaitAction(time_ms=1),
                success=False,
                message=error.dev_message,
                exception=error,
                started_at=dt.datetime.now(),
                ended_at=dt.datetime.now(),
            )
            await self.trajectory.append(result)
            return result

    seen: list[str] = []

    async def record(element: TrajectoryHoldee) -> None:
        seen.append(element.model_dump_json())

    vault = MockVault()
    monkeypatch.setattr(vault, "get_replacement_map", lambda: {secret: PLACEHOLDER})
    async with OwnResults(headless=True, vault=vault) as session:
        session.trajectory.set_callback("any", record)
        _ = await session.aexecute(WaitAction(time_ms=1), raise_on_failure=False)
        replaced = Trajectory()
        replaced.set_callback("execution_result", record)
        session.trajectory = replaced
        _ = await session.aexecute(WaitAction(time_ms=1), raise_on_failure=False)
    assert len(seen) == 2
    assert all(PLACEHOLDER in text for text in seen)
    assert_masked(seen, secret)


@pytest.mark.asyncio
async def test_a_failed_act_wait_is_masked(monkeypatch: pytest.MonkeyPatch) -> None:
    """act's WAIT records its own result (`LocalActDriver.wait_for_change`), naming the page URL when it fails."""
    secret = SECRETS[1]
    async with _session_with_secret(monkeypatch, secret) as session:
        await session.window.page.route("**/*", _serve)
        _ = await session.window.page.goto(f"{ORIGIN}?leak={quote(secret, safe='')}", wait_until="load")

        async def failing_evaluate(*args, **kwargs) -> str:
            raise PlaywrightError(f'<div title="{secret}"> is not attached')

        monkeypatch.setattr(session.window.page, "evaluate", failing_evaluate)
        driver = LocalActDriver(session, capture_signatures=False)
        result = await driver.wait_for_change(100, raise_on_failure=False)
        assert isinstance(result.exception, ActionExecutionError)
        assert PLACEHOLDER in result.message
        assert_masked(result_texts(result), secret)
        assert_masked([step.model_dump_json() for step in session.trajectory.execution_results()], secret)
        with pytest.raises(ActionExecutionError) as raised:
            _ = await driver.wait_for_change(100, raise_on_failure=True)
        assert_masked(error_texts(raised.value), secret)


@pytest.mark.asyncio
async def test_a_failed_extraction_is_masked(monkeypatch: pytest.MonkeyPatch) -> None:
    """A structured scrape whose extraction failed returns, records and raises its error masked."""
    secret = SECRETS[1]

    async def failed_extraction(*args, **kwargs) -> DataSpace:
        return DataSpace(
            markdown="page", structured=StructuredData(success=False, error=f"no field matched {secret}", data=None)
        )

    async with _session_with_secret(monkeypatch, secret) as session:
        await session.window.page.route("**/*", _serve)
        _ = await session.window.page.goto(ORIGIN, wait_until="load")
        monkeypatch.setattr("notte_browser.session.scrape_page", failed_extraction)
        returned = await session.ascrape(instructions="the price", raise_on_failure=False)
        assert isinstance(returned, StructuredData)
        assert returned.error is not None and PLACEHOLDER in returned.error
        assert_masked([returned.model_dump_json()], secret)
        with pytest.raises(ScrapeFailedError) as raised:
            _ = await session.ascrape(instructions="the price", raise_on_failure=True)
        assert_masked(error_texts(raised.value), secret)
        assert_masked([step.model_dump_json() for step in session.trajectory.execution_results()], secret)


@pytest.mark.asyncio
async def test_a_secret_its_placeholder_holds_is_masked_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """The vault password `password` is inside its placeholder `mycoolpassword`: the result, its record, the error
    raised and its type say `mycoolpassword` once, never `mycoolmycoolpassword`."""

    async def failing_execute(*args, **kwargs) -> bool:
        raise ActionExecutionError("click", "https://example.com/?leak=password", reason="covered")

    monkeypatch.setattr(execution, "execute", failing_execute)
    async with _session_with_secret(monkeypatch, "password", PASSWORD) as session:
        result = await session.aexecute(WaitAction(time_ms=1), raise_on_failure=False)
        with pytest.raises(ActionExecutionError) as raised:
            _ = await session.aexecute(WaitAction(time_ms=1), raise_on_failure=True)
        recorded = [step.model_dump_json() for step in session.trajectory.execution_results()]
    expected = f"https://example.com/?leak={PASSWORD}"
    assert isinstance(result.exception, ActionExecutionError)
    for text in [result.message, *error_texts(result.exception), *error_texts(raised.value), *recorded]:
        assert "mycoolmycool" not in text, text
    assert expected in result.message and expected in raised.value.dev_message


@pytest.mark.asyncio
async def test_a_fill_with_a_secret_its_placeholder_holds_says_the_placeholder_once() -> None:
    """The vault password `password` is inside its placeholder: a fill's message, written with the placeholder, keeps
    it as it is, and a failing fill names the page URL with it once."""
    vault = MockVault({ORIGIN: {"username": "cooljohnny1567", "password": "password"}})
    async with NotteSession(headless=True, vault=vault) as session:
        await session.window.page.route("**/*", _serve)
        _ = await session.window.page.goto(ORIGIN, wait_until="load")
        _ = await session.aobserve()
        filled = await session.aexecute(FillAction(id=_node_id(session, "pw"), value=PASSWORD), raise_on_failure=False)
        assert filled.success, filled.message
        _ = await session.aobserve()
        failed = await session.aexecute(
            FillAction(id=_node_id(session, "stubborn"), value="123456"), raise_on_failure=False
        )
        recorded = [step.model_dump_json() for step in session.trajectory.execution_results()]
    assert not failed.success and isinstance(failed.exception, ActionExecutionError)
    assert f"?leak={PASSWORD}" in failed.message
    for text in [filled.message, failed.message, *error_texts(failed.exception), *recorded]:
        assert "mycoolmycool" not in text, text
        assert "?leak=password" not in text, text
