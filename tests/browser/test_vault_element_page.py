"""A vault value is written only into an element of the page that was checked.

An element keeps its handle when a script moves it into another document. A frame can move an input it owns into a
popup it opened (`about:blank` inherits its origin, any page of its own origin too): the element then sits in the main
frame of another page, which has no parent frame, like the top-level document of the page being filled. The pre-fill
check must count only the main frame of that page as top-level, and the write must refuse an element that left the
document it was checked in.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Literal

import pytest
from notte_browser import execution
from notte_browser import vault as vault_module
from notte_browser.driver import ElementHandle, Locator, Page
from notte_browser.session import NotteSession
from notte_browser.vault import (
    CredentialLocatorVerifier,
    locator_frame_origins,
    make_credential_locator_verifier,
)
from notte_core.actions import (
    BaseAction,
    FallbackFillAction,
    FillAction,
    FormFillAction,
    MultiFactorFillAction,
)
from notte_core.credentials import CARD_NUMBER, EMAIL, MFA, PASSWORD, USERNAME
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.dom_tree import NodeSelectors
from notte_core.errors import CrossOriginCredentialError, InsecurePageCredentialError, NotteBaseError
from patchright.async_api import Route

SECRET = "HUNTER2-VAULT-SECRET-CANARY"  # pragma: allowlist secret
BANK = "http://127.0.0.1:8101/"
EVIL_FRAME = "http://127.0.0.1:8102/frame"
EVIL_NESTED = "http://127.0.0.1:8102/nested"
EVIL_POPUP = "http://127.0.0.1:8102/popup"

MoveMode = Literal["append", "adopt"]

# The field and a script that, on `notte-open`, opens a popup and, on `notte-move`, leaves an identical field in place
# and moves the original one into the popup. Events cross JS worlds, so the test drives the page's own world with them.
_MOVER = """
<input id="f" type="password" />
<input id="t" type="text" />
<script>
  let popup = null;
  document.addEventListener('notte-open', (e) => { popup = window.open(e.detail || 'about:blank'); });
  document.addEventListener('notte-move', (e) => {
    const el = document.getElementById(e.detail.id);
    el.parentNode.insertBefore(el.cloneNode(), el);
    const target = popup.document;
    if (e.detail.mode === 'adopt') target.body.appendChild(target.adoptNode(el));
    else target.body.appendChild(el);
  });
</script>
"""

_POPUP_PAGE = "<body></body>"


def _pages(frame_body: str, *, nested: bool = False, sandbox: str | None = None) -> dict[str, str]:
    attrs = f' sandbox="{sandbox}"' if sandbox is not None else ""
    if nested:
        return {
            BANK: f'<iframe id="box" src="{EVIL_FRAME}" width="400" height="200"></iframe>',
            EVIL_FRAME: f'<iframe id="inner" src="{EVIL_NESTED}"{attrs} width="300" height="150"></iframe>',
            EVIL_NESTED: frame_body,
            EVIL_POPUP: _POPUP_PAGE,
        }
    return {
        BANK: f'<iframe id="box" src="{EVIL_FRAME}"{attrs} width="400" height="200"></iframe>',
        EVIL_FRAME: frame_body,
        EVIL_POPUP: _POPUP_PAGE,
    }


async def _serve(pages: dict[str, str], route: Route) -> None:
    body = pages.get(route.request.url)
    if body is None:
        await route.abort()
        return
    await route.fulfill(body=body, content_type="text/html")


def _resolved(action: BaseAction, placeholder: str) -> BaseAction:
    """The action as the vault resolves it for the bank page (`NotteSession._action_with_vault`)."""
    return action.model_copy(update={"value": ValueWithPlaceholder(SECRET, placeholder, source_url=BANK)})


async def _fire(owner: Page, frame_path: list[str], event: str, detail: str | dict[str, str] | None) -> None:
    frame = owner.main_frame
    for name in frame_path:
        frame = next(child for child in frame.child_frames if child.name == name or name in child.url)
    _ = await frame.evaluate(
        "([event, detail]) => document.dispatchEvent(new CustomEvent(event, { detail }))", [event, detail]
    )


async def _popup(session: NotteSession, before: list[Page]) -> Page:
    for _ in range(100):
        new = [p for p in session.window.page.context.pages if p not in before]
        if new:
            return new[0]
        await session.window.page.wait_for_timeout(20)
    raise AssertionError("the frame opened no popup")


async def _popup_values(popup: Page) -> list[str]:
    return await popup.locator("input").evaluate_all("els => els.map((el) => el.value)")


class _MovedOnResolve:
    """A locator whose element is moved into the popup right after the handle is taken: the race the check loses
    when the frame moves its field again and again."""

    def __init__(self, locator: Locator, move: Callable[[], Awaitable[None]]) -> None:
        self._locator: Locator = locator
        self._move: Callable[[], Awaitable[None]] = move

    @property
    def page(self) -> Page:
        return self._locator.page

    async def element_handle(self) -> ElementHandle:
        handle = await self._locator.element_handle()
        await self._move()
        return handle


def _iframe_selector(css: str, frames: list[str]) -> NodeSelectors:
    return NodeSelectors(
        css_selector=css,
        xpath_selector="",
        notte_selector="",
        in_iframe=True,
        in_shadow_root=False,
        iframe_parent_css_selectors=frames,
    )


_LOGIN_ACTIONS: list[tuple[type[BaseAction], str, str]] = [
    (FillAction, PASSWORD, "f"),
    (FillAction, USERNAME, "t"),
    (FillAction, EMAIL, "t"),
    (FallbackFillAction, PASSWORD, "f"),
    (MultiFactorFillAction, MFA, "t"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["append", "adopt"])
@pytest.mark.parametrize(("action_cls", "placeholder", "field_id"), _LOGIN_ACTIONS)
async def test_login_value_refused_for_field_moved_into_a_popup_before_the_check(
    mode: MoveMode, action_cls: type[BaseAction], placeholder: str, field_id: str
) -> None:
    pages = _pages(_MOVER)
    async with NotteSession(headless=True) as session:
        await session.window.page.context.route("**/*", lambda route: _serve(pages, route))
        bank = session.window.page
        _ = await bank.goto(BANK, wait_until="load")
        before = list(bank.context.pages)
        await _fire(bank, [EVIL_FRAME], "notte-open", None)
        popup = await _popup(session, before)
        assert session.window.page is bank

        resolved = _resolved(
            action_cls(id="", value=placeholder, selector=_iframe_selector(f"#{field_id}", ["#box"])), placeholder
        )
        base = make_credential_locator_verifier(resolved, (), BANK)
        assert base is not None

        async def move() -> None:
            await _fire(bank, [EVIL_FRAME], "notte-move", {"id": field_id, "mode": mode})

        async def verify(locator: Locator) -> ElementHandle | None:
            return await base(_MovedOnResolve(locator, move))  # pyright: ignore[reportArgumentType]

        with pytest.raises(CrossOriginCredentialError) as refused:
            _ = await execution.execute(session.window, resolved, verify_locator=verify)
        assert refused.value.frame_origin == "null"
        assert SECRET not in await _popup_values(popup)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("nested", "sandbox", "frames"),
    [
        (True, None, ["#box", "#inner"]),
        (False, "allow-scripts allow-popups", ["#box"]),
    ],
)
async def test_field_moved_into_a_popup_from_nested_or_sandboxed_frames_is_refused(
    nested: bool, sandbox: str | None, frames: list[str]
) -> None:
    pages = _pages(_MOVER, nested=nested, sandbox=sandbox)
    path = [EVIL_FRAME, EVIL_NESTED] if nested else [EVIL_FRAME]
    async with NotteSession(headless=True) as session:
        await session.window.page.context.route("**/*", lambda route: _serve(pages, route))
        bank = session.window.page
        _ = await bank.goto(BANK, wait_until="load")
        before = list(bank.context.pages)
        await _fire(bank, path, "notte-open", None)
        popup = await _popup(session, before)

        resolved = _resolved(FillAction(id="", value=PASSWORD, selector=_iframe_selector("#f", frames)), PASSWORD)
        base = make_credential_locator_verifier(resolved, (), BANK)
        assert base is not None

        async def move() -> None:
            await _fire(bank, path, "notte-move", {"id": "f", "mode": "append"})

        async def verify(locator: Locator) -> ElementHandle | None:
            return await base(_MovedOnResolve(locator, move))  # pyright: ignore[reportArgumentType]

        with pytest.raises(CrossOriginCredentialError):
            _ = await execution.execute(session.window, resolved, verify_locator=verify)
        assert SECRET not in await _popup_values(popup)


@pytest.mark.asyncio
async def test_field_moved_into_a_same_origin_popup_page_and_resolve_origins_are_refused() -> None:
    """A popup of the frame's own origin (not `about:blank`) is another page too, and the resolve step's origins
    (`locator_frame_origins`, read before the vault is asked) count it as opaque."""
    pages = _pages(_MOVER)
    async with NotteSession(headless=True) as session:
        await session.window.page.context.route("**/*", lambda route: _serve(pages, route))
        bank = session.window.page
        _ = await bank.goto(BANK, wait_until="load")
        before = list(bank.context.pages)
        await _fire(bank, [EVIL_FRAME], "notte-open", EVIL_POPUP)
        popup = await _popup(session, before)
        await popup.wait_for_load_state("load")

        async def move() -> None:
            await _fire(bank, [EVIL_FRAME], "notte-move", {"id": "f", "mode": "append"})

        frame_locator = bank.frame_locator("#box").locator("#f")
        assert await locator_frame_origins(_MovedOnResolve(frame_locator, move)) == ("null",)  # pyright: ignore[reportArgumentType]
        assert await popup.locator("#f").count() == 1

        # A card value has its transport checked only, but an element outside the page fails that check too.
        card = _resolved(FillAction(id="", value=CARD_NUMBER, selector=_iframe_selector("#t", ["#box"])), CARD_NUMBER)
        card_verifier = make_credential_locator_verifier(card, (), BANK)
        assert card_verifier is not None

        async def move_text() -> None:
            await _fire(bank, [EVIL_FRAME], "notte-move", {"id": "t", "mode": "adopt"})

        with pytest.raises(InsecurePageCredentialError):
            _ = await card_verifier(_MovedOnResolve(bank.frame_locator("#box").locator("#t"), move_text))  # pyright: ignore[reportArgumentType]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["append", "adopt"])
@pytest.mark.parametrize(
    ("action_cls", "placeholder", "field_id"),
    [(FillAction, PASSWORD, "f"), (FallbackFillAction, PASSWORD, "f"), (MultiFactorFillAction, MFA, "t")],
)
async def test_field_moved_after_the_check_is_not_written(
    mode: MoveMode, action_cls: type[BaseAction], placeholder: str, field_id: str
) -> None:
    """The check passed (the field was in the bank's own document); the write must stay in that document."""
    pages = {BANK: _MOVER}
    async with NotteSession(headless=True) as session:
        await session.window.page.context.route("**/*", lambda route: _serve(pages, route))
        bank = session.window.page
        _ = await bank.goto(BANK, wait_until="load")
        before = list(bank.context.pages)
        await _fire(bank, [], "notte-open", None)
        popup = await _popup(session, before)

        resolved = _resolved(action_cls(id="", value=placeholder, selector=f"#{field_id}"), placeholder)
        base = make_credential_locator_verifier(resolved, (), BANK)
        assert base is not None

        async def verify_then_move(locator: Locator) -> ElementHandle | None:
            handle = await base(locator)
            await _fire(bank, [], "notte-move", {"id": field_id, "mode": mode})
            return handle

        with pytest.raises(NotteBaseError):
            _ = await execution.execute(session.window, resolved, verify_locator=verify_then_move)
        assert SECRET not in await _popup_values(popup)


@pytest.mark.asyncio
async def test_form_fill_field_moved_after_the_check_is_not_written(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = {BANK: _MOVER}
    async with NotteSession(headless=True) as session:
        await session.window.page.context.route("**/*", lambda route: _serve(pages, route))
        bank = session.window.page
        _ = await bank.goto(BANK, wait_until="load")
        before = list(bank.context.pages)
        await _fire(bank, [], "notte-open", None)
        popup = await _popup(session, before)

        make_verifiers = vault_module.make_form_fill_field_verifiers

        def moving_verifiers(
            action: FormFillAction, allowed: tuple[str, ...], fallback: str
        ) -> dict[str, CredentialLocatorVerifier]:
            def wrap(verifier: CredentialLocatorVerifier) -> CredentialLocatorVerifier:
                async def verify_then_move(locator: Locator) -> ElementHandle | None:
                    handle = await verifier(locator)
                    await _fire(bank, [], "notte-move", {"id": "f", "mode": "append"})
                    return handle

                return verify_then_move

            return {name: wrap(v) for name, v in make_verifiers(action, allowed, fallback).items()}

        monkeypatch.setattr(execution, "make_form_fill_field_verifiers", moving_verifiers)
        action = FormFillAction(value={"password": ValueWithPlaceholder(SECRET, PASSWORD, source_url=BANK)})
        with pytest.raises(NotteBaseError):
            _ = await execution.execute_browser_action(session.window, action)
        assert SECRET not in await _popup_values(popup)


@pytest.mark.asyncio
async def test_fields_that_stay_in_the_checked_page_are_still_filled() -> None:
    same_frame = "http://127.0.0.1:8101/login"
    pages = {
        BANK: f'<input id="top" type="password" /><iframe id="box" src="{same_frame}"></iframe>',
        same_frame: '<input id="f" type="password" />',
    }
    async with NotteSession(headless=True) as session:
        await session.window.page.context.route("**/*", lambda route: _serve(pages, route))
        bank = session.window.page
        _ = await bank.goto(BANK, wait_until="load")
        for action in (
            FillAction(id="", value=PASSWORD, selector="#top"),
            FillAction(id="", value=PASSWORD, selector=_iframe_selector("#f", ["#box"])),
        ):
            resolved = _resolved(action, PASSWORD)
            verifier = make_credential_locator_verifier(resolved, (), BANK)
            assert verifier is not None
            _ = await execution.execute(session.window, resolved, verify_locator=verifier)
        assert await bank.locator("#top").input_value() == SECRET
        assert await bank.frame_locator("#box").locator("#f").input_value() == SECRET
