"""Local session workflow: lifecycle → observe → execute → scrape.

BrowserWindow owns page state and operations; playwright owns launch/connect setup.
Execution, files, scraping, bounded evaluation and vault substitution live in their
named modules. This facade keeps snapshots, credentials, result/raise ordering,
trajectory events, and the public sync/async methods and generated overloads.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import weakref
from collections import ChainMap
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypedDict, Unpack, cast, overload

import requests
from notte_core._sync import run_sync
from notte_core.act import (
    ActHistory,
    ActResult,
    Choice,
    Decider,
    ObservedPage,
    close_decider,
    default_decider,
    run_act,
    run_check,
    run_choose,
    same_target,
)
from notte_core.act.context import element_contexts
from notte_core.act.freshness import ELEMENT_SIGNATURES_JS, Signatures, signature_xpaths
from notte_core.act.privacy import document_mask
from notte_core.act.runner import DialogAnswer, JsDialog
from notte_core.act.settle import SUGGESTIONS_JS
from notte_core.act.space import covered_by_dialog, shown_contexts
from notte_core.act.wait import (
    EMPTY_PAGE_WAIT_MS,
    WAIT_FOR_CHANGE_JS,
    interrupted_by_navigation,
    wait_failure,
    wait_result,
)
from notte_core.actions import (
    BaseAction,
    EvaluateJsAction,
    FallbackFillAction,
    FillAction,
    FormFillAction,
    GotoAction,
    GotoNewTabAction,
    InteractionAction,
    MultiFactorFillAction,
    # ReadFileAction,
    ScrapeAction,
    SelectDropdownOptionAction,
    ToolAction,
)
from notte_core.actions.typedicts import (
    CaptchaSolveActionDict,
    CheckActionDict,
    ClickActionDict,
    CloseTabActionDict,
    DownloadFileActionDict,
    EvaluateJsActionDict,
    FallbackFillActionDict,
    FillActionDict,
    FormFillActionDict,
    GoBackActionDict,
    GoForwardActionDict,
    GotoActionDict,
    GotoNewTabActionDict,
    MouseClickActionDict,
    MouseDragActionDict,
    MouseMoveActionDict,
    MultiFactorFillActionDict,
    PressKeyActionDict,
    ReloadActionDict,
    ScrollDownActionDict,
    ScrollUpActionDict,
    SelectDropdownOptionActionDict,
    SwitchTabActionDict,
    UploadFileActionDict,
    WaitActionDict,
    parse_action,
)
from notte_core.config import CookieDict, RaiseCondition, config, create_or_append_cookies_to_file
from notte_core.credentials.base import BaseVault, fill_values
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.data import DataSpace, StructuredData, TBaseModel
from notte_core.dom_tree import NodeSelectors
from notte_core.errors import (
    ActionExecutionError,
    EvaluateJsNoDataError,
    EvaluateJsResultLimitError,
    InvalidActionError,
    NotteBaseError,
    RateLimitError,
    mask_error,
)
from notte_core.extraction import StructuredExtractor
from notte_core.fetch import FetchCredentials, FetchData, build_fetch_script, response_from_evaluated
from notte_core.logging import logger, timeit
from notte_core.observation import ExecutionResult, Observation, Screenshot, SerializedError, TimedSpan
from notte_core.profiling import profiler
from notte_core.resource import AsyncResource, SyncResource
from notte_core.snapshot import BrowserSnapshot
from notte_core.storage import BaseStorage
from notte_core.telemetry import track_usage
from notte_core.trajectory import Trajectory, TrajectoryHoldee
from notte_core.types import (
    LocalSessionStartRequest,
    LocalSessionStartRequestDict,
    PaginationParams,
    PaginationParamsDict,
    ScrapeMarkdownParamsDict,
    ScrapeParams,
    ScrapeParamsDict,
)
from pydantic import BaseModel, RootModel, ValidationError
from typing_extensions import override

from notte_browser import execution
from notte_browser.action_space import build_action_space
from notte_browser.captcha import captcha_solver_available
from notte_browser.dom.locate import locate_element
from notte_browser.driver import Dialog, Frame, JSHandle, Locator, Page
from notte_browser.errors import (
    BrowserNotStartedError,
    CaptchaSolverNotAvailableError,
    InboxActionNotSupportedLocallyError,
    NoSnapshotObservedError,
    NoStorageObjectProvidedError,
    PlaywrightError,
    ScrapeFailedError,
    ScrapeIsNotAnActionError,
    action_text_mask,
)
from notte_browser.evaluation_result import evaluate_page
from notte_browser.js import script
from notte_browser.playwright import connect, launch
from notte_browser.resolution import resolve, resolve_selectors
from notte_browser.scrape import default_extractor, scrape_page
from notte_browser.settle import PageSettle, page_script
from notte_browser.vault import VaultSecretsScreenshotMask, make_credential_locator_verifier, resolve_vault_action
from notte_browser.window import BrowserWindow, BrowserWindowOptions

if TYPE_CHECKING:
    from notte_sdk.endpoints.personas import BasePersona

# act()'s page scripts, watching the page as the session's settle does
_WAIT_FOR_CHANGE_JS = page_script(WAIT_FOR_CHANGE_JS)
_SUGGESTIONS_JS = page_script(SUGGESTIONS_JS)
_INNER_SCROLL_JS = script("act_scroll_directions.js")


class _NavigationEntry(TypedDict):
    url: str


class LocalActDriver:
    """How `act()` / `choose()` / `check()` read and drive a local session (`notte_core.act.ActDriver`).

    The session's last snapshot gives the live element state; its observation supplies the masked fingerprint.
    The freshness check
    reads element signatures by XPath (`notte_core.act.freshness`): all of them right after the
    snapshot, the target's right before acting. Targets without a signature (iframes, shadow roots)
    fall back to a new snapshot without screenshot.

    The action runs on the element of the snapshot the decision was checked against, even if another call
    observes the session meanwhile (which renumbers the ids of the session's own snapshot). It returns once the
    page has settled (`notte_core.act.settle`): the session's `execute()` waits for what a click or a key press
    started (a navigation, a new tab, which it switches to); the driver for what the other actions started.
    """

    def __init__(self, session: NotteSession, *, capture_signatures: bool = True) -> None:
        self.session: NotteSession = session
        # an action ran since the session's last observation: if the next one offers no element, the action made
        # every element disappear (the page caught between two states), and the page is observed again
        self._after_action: bool = session._act_history.acted_since_observed()  # pyright: ignore[reportPrivateUsage]
        self._signatures: Signatures = Signatures(None)
        self._capture_signatures: bool = capture_signatures
        # the snapshot the decision is taken (then checked) on: action ids are resolved against it
        self._snapshot: BrowserSnapshot | None = None

    @property
    def has_vault(self) -> bool:
        return self.session.vault is not None

    def secret_replacements(self) -> Mapping[str, str]:
        vault = self.session.vault
        return {} if vault is None else vault.get_replacement_map()

    async def _read_signatures(self, xpaths: dict[str, str]) -> Signatures:
        try:
            result: dict[str, Any] = await self.session.window.page.evaluate(ELEMENT_SIGNATURES_JS, xpaths)
        except PlaywrightError:
            return Signatures(None)
        return Signatures(result)

    async def observe(self, observation: Observation | None) -> ObservedPage:
        # Caller-supplied observations have no signatures tied to their capture. Refresh
        # before executable decisions rather than endorsing old data with new signatures.
        if observation is None or self._capture_signatures:
            observation = await self.session.aobserve()
            if self._after_action and len(observation.space.interaction_actions) == 0:
                # the action made every element disappear: a page caught between two states (the page made inert, the
                # dialog opening over it not rendered yet). Observed again: right away (it may have changed while it
                # was observed), then once it has changed and settled
                self._after_action = False
                observation = await self.session.aobserve()
                if len(observation.space.interaction_actions) == 0 and await self._changes(EMPTY_PAGE_WAIT_MS):
                    observation = await self.session.aobserve()
        snapshot = self.session._snapshot  # pyright: ignore[reportPrivateUsage]
        # the live state only applies if the observation was built from the session's last snapshot
        self._snapshot = snapshot if snapshot is not None and snapshot.metadata == observation.metadata else None
        if snapshot is not None and snapshot.metadata == observation.metadata:
            page = ObservedPage.from_observation(observation, snapshot.element_states(), observation.fingerprint)
            page = replace(page, contexts=element_contexts(snapshot.dom_node))
        else:
            page = ObservedPage.from_observation(observation)
        try:
            inner_scroll = await self._inner_scroll()
        except PlaywrightError:
            # navigated meanwhile: the next observation reads the new page
            inner_scroll = {}
        can_go_back, history_index = await self._history()
        page = replace(page, inner_scroll=inner_scroll, can_go_back=can_go_back, history_index=history_index)
        if self._capture_signatures:
            self._signatures = await self._read_signatures(signature_xpaths(page))
            page = replace(page, readonly=self._signatures.readonly())
        return page

    async def _inner_scroll(self) -> dict[Literal["up", "down"], str]:
        """The inner scroll boxes a scroll targets (`js/act_scroll_directions.js`): the page's first, then those of its
        frames in sight, each with a selector that enters its frames."""
        page = self.session.window.page
        targets: dict[Literal["up", "down"], str] = await page.evaluate(_INNER_SCROLL_JS)
        # the selector prefix that enters each frame, None for a frame out of sight
        prefixes: dict[Frame, str | None] = {page.main_frame: ""}

        async def prefix(frame: Frame) -> str | None:
            if frame not in prefixes:
                parent = frame.parent_frame
                outer = None if parent is None else await prefix(parent)
                prefixes[frame] = None
                if outer is not None:
                    element = await frame.frame_element()
                    try:
                        path: str | None = await element.evaluate(f"element => ({_INNER_SCROLL_JS})(element)")
                    finally:
                        await element.dispose()
                    if path is not None:
                        prefixes[frame] = f"{outer}css={path} >> internal:control=enter-frame >> "
            return prefixes[frame]

        for frame in page.frames:
            if frame is page.main_frame or ("up" in targets and "down" in targets):
                continue
            try:
                outer = await prefix(frame)
                if outer is None:
                    continue
                inner: dict[Literal["up", "down"], str] = await frame.evaluate(_INNER_SCROLL_JS)
            except PlaywrightError:
                # detached meanwhile
                continue
            for direction, path in inner.items():
                _ = targets.setdefault(direction, f"{outer}css={path}")
        return targets

    async def _history(self) -> tuple[bool, int | None]:
        """Whether the tab has a page of its own to go back to, and its position in its history (None when unknown).
        It has none when a link opened it (no previous entry), nor on the first page the session opened (the previous
        entry is the blank page the tab started on, and going back loses the page). True when unknown (no CDP)."""
        window = self.session.window
        if not window.is_chromium_based:
            return True, None
        try:
            session = await window.get_cdp_session()
            history: Mapping[str, int | list[_NavigationEntry]] = await session.send("Page.getNavigationHistory")  # pyright: ignore[reportUnknownMemberType]
        except PlaywrightError:
            return True, None
        index = cast(int, history["currentIndex"])
        entries = cast(list[_NavigationEntry], history["entries"])
        return index >= 2 or (index == 1 and entries[0]["url"] != "about:blank"), index

    async def _changes(self, timeout_ms: int) -> bool:
        """The page changes (DOM or URL) within `timeout_ms`, and has settled since (`notte_core.act.wait`)."""
        page = self.session.window.page
        url = page.url
        try:
            outcome: str = await page.evaluate(_WAIT_FOR_CHANGE_JS, timeout_ms)
        except PlaywrightError as e:
            return interrupted_by_navigation(str(e), url, page.url)
        return outcome != "unchanged"

    async def is_fresh(self, page: ObservedPage, element_id: str | None, *, focus: bool = False) -> bool:
        before = self._signatures
        if before.url is not None and before.url != page.url:
            return False
        # without a baseline (the signature script failed after observing), compare a new snapshot. So does a target
        # shown with its section's titles: the element signature does not cover what is around it
        fast = (element_id is None and (not focus or before.focus_consistent(page))) or (
            element_id is not None and before.consistent(page, element_id) and element_id not in shown_contexts(page)
        )
        if before.url is not None and fast:
            xpaths = {} if element_id is None else signature_xpaths(page, element_id)
            return before.matches(await self._read_signatures(xpaths), element_id, focus=focus)
        snapshot = await self.session.window.snapshot(screenshot=False)
        # actions resolve their ids against the snapshot just checked
        self.session.snapshot = snapshot
        self._snapshot = snapshot
        space = build_action_space(snapshot.dom_node, secrets=self.secret_replacements())
        current = ObservedPage(
            url=snapshot.metadata.url,
            title=snapshot.metadata.title,
            description=space.description,
            actions=list(space.interaction_actions),
            viewport=snapshot.metadata.viewport,
            states=snapshot.element_states(),
            fingerprint=snapshot.fingerprint(),
            contexts=element_contexts(snapshot.dom_node),
        )
        # a dialog that opened over the page since the observation: the decider did not see it
        if covered_by_dialog(current.description) and not covered_by_dialog(page.description):
            return False
        if focus and before.url is not None:
            # Enter goes to the focused element: a new observation does not tell that it moved
            now = await self._read_signatures({})
            if now.url != before.url or now.focus != before.focus:
                return False
        return same_target(page, current, element_id)

    async def execute(
        self,
        action: BaseAction,
        raise_on_failure: bool,
        *,
        dialogs: Callable[[JsDialog], Awaitable[DialogAnswer]] | None = None,
    ) -> ExecutionResult:
        if dialogs is None:
            return await self._execute(action, raise_on_failure)
        page = self.session.window.page
        context = page.context
        # the action's page and the tabs it opens: another tab's dialog is not the action's to answer
        others = {tab for tab in context.pages if tab is not page}
        pending: set[asyncio.Task[None]] = set()

        async def on_dialog(dialog: Dialog) -> None:
            # A listener answers every dialog itself (without one, the driver dismisses them): one that is not the
            # action's, or that gets no answer, is dismissed, as it was before.
            accept, text = False, None
            if dialog.page not in others:
                try:
                    accept, text = await dialogs(JsDialog(dialog.type, dialog.message, dialog.default_value))
                except Exception as e:
                    logger.warning(f"act: dismissed a {dialog.type} dialog without an answer: {type(e).__name__}")
            try:
                if accept:
                    await dialog.accept(text if text is not None else dialog.default_value)
                else:
                    await dialog.dismiss()
            except PlaywrightError:
                # the page or its dialog is gone
                pass

        def on_dialog_event(dialog: Dialog) -> None:
            pending.add(asyncio.ensure_future(on_dialog(dialog)))

        context.on("dialog", on_dialog_event)
        try:
            return await self._execute(action, raise_on_failure)
        finally:
            _ = context.remove_listener("dialog", on_dialog_event)
            # a dialog still being answered changes the page: the action ends once it is answered
            if pending:
                _ = await asyncio.gather(*pending, return_exceptions=True)

    async def _execute(self, action: BaseAction, raise_on_failure: bool) -> ExecutionResult:
        if isinstance(action, InteractionAction) and action.selector is None and self._snapshot is not None:
            # pin the element with the selectors of the checked snapshot, not by an id that another
            # observation of the session may have given to another element
            node = self._snapshot.dom_node.interaction_nodes_by_id.get(action.id)
            if node is not None:
                action = action.model_copy(update={"selector": await resolve_selectors(node)})
        # the next observation must see what the action started: `execute()` waits for it after a click, a key
        # press or a back / forward, the driver after the others (a re-render, suggestions after typing)
        if execution.waits_for_reaction(action):
            return await self.session.aexecute(action, raise_on_failure=raise_on_failure)
        page = self.session.window.page
        settle = await PageSettle.start(page)
        suggestions = await self._suggestions(page) if isinstance(action, FillAction) else None
        try:
            result = await self.session.aexecute(action, raise_on_failure=raise_on_failure)
            settle.acted()
            if result.success:
                await settle.wait(
                    expect=None if suggestions is None else lambda: suggestions.evaluate("s => s.changed()")
                )
        finally:
            await settle.close()
            if suggestions is not None:
                try:
                    await suggestions.dispose()
                except PlaywrightError:
                    # the document is gone, and the handle with it
                    pass
        return result

    @staticmethod
    async def _suggestions(page: Page) -> JSHandle | None:
        try:
            return await page.evaluate_handle(_SUGGESTIONS_JS)
        except PlaywrightError:
            return None

    @staticmethod
    async def _settle(page: Page, url: str, started: dt.datetime, timeout_ms: int) -> None:
        """After a navigation ended the wait: let the new page commit and load, within what is left of the wait. A
        page still loading then is observed as it is, and the decider can wait again."""

        def left() -> float:
            return timeout_ms - (dt.datetime.now(dt.timezone.utc) - started).total_seconds() * 1000

        try:
            if page.url == url and left() > 0:
                # the page script stops when the navigation starts, before the new URL is committed
                await page.wait_for_url(lambda current: current != url, wait_until="commit", timeout=left())
            if left() > 0:
                await page.wait_for_load_state("load", timeout=left())
        except PlaywrightError:
            pass

    async def wait_for_change(self, timeout_ms: int, raise_on_failure: bool) -> ExecutionResult:
        started = dt.datetime.now(dt.timezone.utc)
        page = self.session.window.page
        url = page.url
        try:
            outcome: str = await page.evaluate(_WAIT_FOR_CHANGE_JS, timeout_ms)
            result = wait_result(outcome, started, timeout_ms)
        except PlaywrightError as e:
            if interrupted_by_navigation(str(e), url, page.url):
                await self._settle(page, url, started, timeout_ms)
                result = wait_result("navigated", started, timeout_ms)
            else:
                result = wait_failure(str(e).splitlines()[0] if str(e) else type(e).__name__, url, started, timeout_ms)
        # recorded like the session's other actions
        await self.session.trajectory.append(result)
        if raise_on_failure and result.exception is not None:
            raise result.exception
        return result


def _masked_selector(action: BaseAction, mask: Callable[[str], str]) -> BaseAction:
    """`action` with `mask` applied to its selector's `notte_selector` (the page URL followed by element hashes), as a
    result records it; a copy, the action itself unchanged (its selector is shared with the snapshot's DOM node)."""
    selector = getattr(action, "selector", None)
    if not isinstance(selector, NodeSelectors) or not selector.notte_selector:
        return action
    notte_selector = mask(selector.notte_selector)
    if notte_selector == selector.notte_selector:
        return action
    return action.model_copy(update={"selector": selector.model_copy(update={"notte_selector": notte_selector})})


# TODO: ACT callback
class NotteSession(AsyncResource, SyncResource):
    @track_usage("local.session.create")
    def __init__(
        self,
        *,
        raise_on_failure: bool = config.raise_on_session_execution_failure,
        cookie_file: str | Path | None = None,
        storage: BaseStorage | None = None,
        vault: BaseVault | None = None,
        persona: BasePersona | None = None,
        window: BrowserWindow | None = None,
        keep_alive: bool = False,
        extractor: StructuredExtractor | None = None,
        **data: Unpack[LocalSessionStartRequestDict],
    ) -> None:
        if storage is not None and storage.is_remote:
            raise ValueError(
                "RemoteFileStorage is not supported for local sessions. Use a local storage implementation instead."
            )
        # CAPTCHA solving is a cloud SDK capability. Keep local sessions
        # runnable by default while preserving an explicit opt-in error.
        _ = data.setdefault("solve_captchas", False)
        self._request: LocalSessionStartRequest = LocalSessionStartRequest.model_validate(data)
        if self._request.solve_captchas and not captcha_solver_available():
            raise CaptchaSolverNotAvailableError()
        self._event_loop: asyncio.AbstractEventLoop | None = None
        if window is not None:
            try:
                self._event_loop = asyncio.get_running_loop()
            except RuntimeError:
                pass
        self._window: BrowserWindow | None = window
        self._verbose: bool = config.verbose
        self.storage: BaseStorage | None = storage
        # Structured scraping hands the page markdown to `extractor` (by default `notte_llm.LlmExtractor`, if installed).
        self._extractor: StructuredExtractor | None = extractor
        self._vault: BaseVault | None = None
        # Assigning through the `vault` property also masks the vault's secrets in screenshots.
        self.vault = vault
        if persona is not None:
            self.attach_persona(persona)
        else:
            self.persona: BasePersona | None = None
        self.default_raise_on_failure: bool = raise_on_failure
        # the results and errors masked already (`_masked_result`, `_raised`): each is masked once
        self._masked_results: dict[int, weakref.ref[ExecutionResult]] = {}
        self._masked_errors: weakref.WeakSet[BaseException] = weakref.WeakSet()
        self.trajectory = Trajectory()
        self._snapshot: BrowserSnapshot | None = None
        self._cookie_file: Path | None = Path(cookie_file) if cookie_file is not None else None
        self._keep_alive: bool = keep_alive
        # `act()`: decider resolved on first use (never loads an LLM before), last actions sent as history
        self._decider: Decider | None = None
        self._act_history: ActHistory = ActHistory()
        self._keep_alive_msg: str = "🌌 Keep alive mode enabled, skipping session stop... Use `session.close()` to manually stop the session. Never `keep_alive=True` is production."

    def _check_event_loop(self) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return  # Reading properties from synchronous code does not perform I/O.
        if self._event_loop is not None and self._event_loop is not loop:
            raise RuntimeError(
                "This session belongs to another event loop. Use sync methods after start(), "
                + "or async methods on the same loop after await astart(); do not mix them."
            )

    def attach_persona(self, persona: BasePersona) -> None:
        """Use the persona's vault (if any) for credential placeholders. Read its inbox with `persona.emails()`."""
        self.persona = persona
        if self.vault is None and persona.has_vault:
            self.vault = persona.vault

    def set_vault(self, vault: BaseVault | None) -> None:
        self.vault = vault

    @property
    def vault(self) -> BaseVault | None:
        return self._vault

    @vault.setter
    def vault(self, vault: BaseVault | None) -> None:
        self._vault = vault
        self._sync_screenshot_mask()

    def _sync_screenshot_mask(self) -> None:
        """Mask the vault's secrets in every screenshot while a vault is attached.

        A custom mask set on the window by the caller is left untouched.
        """
        if self._window is None:
            return
        current = self._window.screenshot_mask
        if self._vault is not None:
            if current is None or isinstance(current, VaultSecretsScreenshotMask):
                self._window.screenshot_mask = VaultSecretsScreenshotMask(vault=self._vault)
        elif isinstance(current, VaultSecretsScreenshotMask):
            self._window.screenshot_mask = None

    @track_usage("local.session.cookies.set")
    async def aset_cookies(
        self, cookies: list[CookieDict] | None = None, cookie_file: str | Path | None = None
    ) -> None:
        await self.window.set_cookies(cookies=cookies, cookie_path=cookie_file)

    @staticmethod
    def script(storage: BaseStorage | None = None, **data: Unpack[LocalSessionStartRequestDict]) -> NotteSession:
        return NotteSession(storage=storage, raise_on_failure=True, **data)

    @track_usage("local.session.cookies.get")
    async def aget_cookies(self) -> list[CookieDict]:
        return await self.window.get_cookies()

    def set_cookies(self, cookies: list[CookieDict] | None = None, cookie_file: str | Path | None = None) -> None:
        _ = run_sync(self.aset_cookies(cookies=cookies, cookie_file=cookie_file))

    def get_cookies(self) -> list[CookieDict]:
        return run_sync(self.aget_cookies())

    @override
    @track_usage("local.session.start")
    async def astart(self) -> None:
        self._check_event_loop()
        if self._window is not None:
            self._event_loop = asyncio.get_running_loop()
            return
        options = BrowserWindowOptions.from_request(self._request)
        self._event_loop = asyncio.get_running_loop()
        try:
            self._window = (
                await connect(options.cdp_url, options) if options.cdp_url is not None else await launch(options)
            )
        except BaseException:
            self._event_loop = None
            raise
        self._sync_screenshot_mask()
        if self._cookie_file is not None:
            if Path(self._cookie_file).exists():
                logger.info(f"🍪 Automatically loading cookies from {self._cookie_file}")
                await self.aset_cookies(cookie_file=self._cookie_file)
            else:
                logger.warning(f"🍪 Cookie file {self._cookie_file} not found, skipping cookie loading")

    @override
    @track_usage("local.session.stop")
    async def astop(self) -> None:
        self._check_event_loop()
        if self._cookie_file is not None:
            try:
                cookies = await self.aget_cookies()
                create_or_append_cookies_to_file(self._cookie_file, cookies)
            except Exception as e:
                logger.error(f"🍪 Error saving cookies to {self._cookie_file}: {e}")
        if self._keep_alive:
            logger.info(self._keep_alive_msg)
            return
        self._release_decider()
        await self.window.close()
        self._window = None
        self._event_loop = None

    @override
    def start(self) -> None:
        _ = run_sync(self.astart())

    @override
    def stop(self) -> None:
        if self._keep_alive:
            logger.info(self._keep_alive_msg)
            return
        _ = run_sync(self.astop())

    @property
    def window(self) -> BrowserWindow:
        self._check_event_loop()
        if self._window is None:
            raise BrowserNotStartedError()
        return self._window

    @property
    def snapshot(self) -> BrowserSnapshot:
        if self._snapshot is None:
            raise NoSnapshotObservedError()
        return self._snapshot

    @snapshot.setter
    def snapshot(self, value: BrowserSnapshot | None) -> None:  # pyright: ignore [reportPropertyTypeMismatch]
        self._snapshot = value

    @property
    def page(self) -> Page:
        return self.window.page

    @property
    async def apage(self) -> Page:
        return self.window.page

    # ---------------------------- observe, step functions ----------------------------

    @track_usage("local.session.screenshot")
    async def ascreenshot(self) -> Screenshot:
        screenshot_bytes = await self.window.screenshot()
        screenshot = Screenshot(raw=screenshot_bytes)
        await self.trajectory.append(screenshot)
        return screenshot

    def screenshot(
        self,
    ) -> Screenshot:
        return run_sync(self.ascreenshot())

    @timeit("observe")
    @track_usage("local.session.observe")
    async def aobserve(self, **pagination: Unpack[PaginationParamsDict]) -> Observation:
        """Snapshot the page and list its interaction actions.

        The pagination parameters are kept for parity with the SDK's `observe`, but a local session
        always lists every action: they are validated and otherwise ignored.
        """
        self._check_event_loop()
        # Profile with URL attribute
        async with profiler.profile("aobserve", service_name="observation") as span:
            if span is not None:
                span.set_attribute("url", self.window.page.url)

            try:
                return await self._aobserve_impl(**pagination)
            except Exception as e:
                # an error naming the page (its URL) is raised with the session's vault secrets masked
                replacement = self._raised(e)
                if replacement is e:
                    raise
            # (raised outside the `except`, which would chain it to the error it replaces)
            raise replacement

    async def _aobserve_impl(self, **pagination: Unpack[PaginationParamsDict]) -> Observation:
        # --------------------------------
        # ------ Step 1: snapshot --------
        # --------------------------------

        with TimedSpan.capture() as span:
            # a tab the last action opened after `execute` returned
            await self.window.switch_to_new_tab(verbose=self._verbose)
            # ensure we're on a page
            is_page_default = self.window.page.url == "about:blank"

            if is_page_default:
                logger.info(
                    "Session url is 'about:blank': returning empty observation. Perform goto action before observing to get a more meaningful observation."
                )
                obs = Observation.empty()
                await self.trajectory.append(obs)
                return obs

            self.snapshot = await self.window.snapshot()

            if config.verbose:
                logger.debug(f"ℹ️ snapshot inodes IDs: {[node.id for node in self.snapshot.interaction_nodes()]}")

            # --------------------------------
            # ---- Step 2: action listing ----
            # --------------------------------

            _ = PaginationParams.model_validate(pagination)
            if config.verbose:
                logger.info(f"🧿 observing page {self.snapshot.metadata.url}")
            # values the vault typed are masked in the description (which renders what each control holds) and in the
            # element states the observation carries (and serializes)
            secrets = {} if self.vault is None else self.vault.get_replacement_map()
            space = build_action_space(self.snapshot.dom_node, secrets=secrets)

        # --------------------------------
        # ------- Step 3: tracing --------
        # --------------------------------

        obs = Observation.from_snapshot(self.snapshot, space=space, span=span.close(), secrets=secrets)

        await self.trajectory.append(obs)
        return obs

    def observe(self, **pagination: Unpack[PaginationParamsDict]) -> Observation:
        return run_sync(self.aobserve(**pagination))

    async def locate(self, action: BaseAction) -> Locator | None:
        action_with_selector = await resolve(action, self._snapshot)
        if isinstance(action_with_selector, InteractionAction) and action_with_selector.selectors is not None:
            locator: Locator = await locate_element(self.window.page, action_with_selector.selectors)
            assert isinstance(action_with_selector, InteractionAction) and action_with_selector.selector is not None
            return locator
        return None

    async def _action_with_vault(self, action: BaseAction) -> BaseAction:
        # Only fill-type actions support credential replacement
        _SUPPORTED = (FormFillAction, FillAction, FallbackFillAction, MultiFactorFillAction, SelectDropdownOptionAction)
        if (
            self.vault is None
            or not isinstance(action, _SUPPORTED)
            or not self.vault.has_unresolved_placeholders(action)
        ):
            return action

        if self._window is not None:
            self.snapshot = await self.window.snapshot()
        snapshot = self.snapshot
        return await resolve_vault_action(action, self.vault, snapshot, self.locate)

    # BEGIN GENERATED OVERLOADS: aexecute (scripts/generate_action_overloads.py)
    @overload
    async def aexecute(self, action: BaseAction, *, raise_on_failure: bool | None = None) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[FormFillActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[GotoActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[GotoNewTabActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[CloseTabActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[SwitchTabActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[GoBackActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[GoForwardActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[ReloadActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[WaitActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[PressKeyActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[ScrollUpActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[ScrollDownActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[MouseClickActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[MouseMoveActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[MouseDragActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[CaptchaSolveActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[EvaluateJsActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[ClickActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[FillActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[MultiFactorFillActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[FallbackFillActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[CheckActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[SelectDropdownOptionActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[UploadFileActionDict]
    ) -> ExecutionResult: ...
    @overload
    async def aexecute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[DownloadFileActionDict]
    ) -> ExecutionResult: ...

    # END GENERATED OVERLOADS: aexecute

    @timeit("aexecute")
    @track_usage("local.session.execute")
    async def aexecute(
        self,
        action: BaseAction | None = None,
        *,
        raise_on_failure: bool | None = None,
        **kwargs: Any,
    ) -> ExecutionResult:
        """
        Execute an action, either by passing a BaseAction as the first argument, or by passing action fields as kwargs.
        """
        self._check_event_loop()
        # Profile with action type attribute
        async with profiler.profile("aexecute", service_name="execution") as span:
            # what an action's code logs of the page is masked as its result is (`notte_browser.errors.log_text`)
            token = action_text_mask.set(self._mask_text)
            try:
                result = await self._aexecute_impl(action, raise_on_failure=raise_on_failure, **kwargs)
            except Exception as e:
                # the error raised to the caller (`raise_on_failure`, `RaiseCondition.IMMEDIATELY`, or one the session
                # lets through) is masked as the result is
                replacement = self._raised(e)
                if replacement is e:
                    raise
            else:
                if span is not None and result.action is not None:
                    span.set_attribute("action_type", result.action.type)
                # here too, not only where `_aexecute_impl` builds it: a subclass can build results of its own
                return self._masked_result(result)
            finally:
                action_text_mask.reset(token)
            # (raised outside the `except`, which would chain it to the error it replaces)
            raise replacement

    async def _aexecute_impl(
        self,
        action: BaseAction | None = None,
        *,
        raise_on_failure: bool | None = None,
        **kwargs: Any,
    ) -> ExecutionResult:
        """
        Execute an action, either by passing a BaseAction as the first argument, or by passing action fields as kwargs.
        """
        step_action = parse_action(action, **kwargs)

        message = None
        exception = None
        scraped_data = None
        resolved_action = None

        with TimedSpan.capture() as span:
            try:
                # --------------------------------
                # --- Step 1: action resolution --
                # --------------------------------

                resolved_action = await resolve(step_action, self._snapshot, verbose=config.verbose)
                if config.verbose:
                    logger.info(f"🌌 starting execution of action '{resolved_action.type}' ...")
                # --------------------------------
                # ----- Step 2: execution -------
                # --------------------------------

                message = resolved_action.execution_message()
                exception: Exception | None = None

                match resolved_action:
                    case ScrapeAction():
                        raise ScrapeIsNotAnActionError()
                    case EvaluateJsAction(code=code):
                        # a tab an earlier action opened late is not switched to after this one (`execution.execute`
                        # does the same for the other actions)
                        await self.window.watch_new_tabs(False)
                        success, evaluation_message, scraped_data = await evaluate_page(self.window.page, code)
                        if evaluation_message is not None:
                            message = evaluation_message
                    case ToolAction():
                        raise InboxActionNotSupportedLocallyError(resolved_action)
                    case _:
                        resolved_action = await self._action_with_vault(resolved_action)
                        verify_locator = make_credential_locator_verifier(
                            resolved_action,
                            self.vault.allowed_iframe_origins if self.vault is not None else (),
                            self._snapshot.metadata.url if self._snapshot is not None else self.window.page.url,
                        )
                        # Remember before typing: even a failed fill may put a credential on the page. Retain it
                        # after the vault is replaced or detached, using the session's existing privacy state.
                        privacy = self._act_history.privacy
                        if self.vault is not None:
                            privacy.remember_secrets(self.vault.get_replacement_map())
                        privacy.remember_secrets(
                            {
                                value.get_secret_value(): value.placeholder_value
                                for value in fill_values(resolved_action)
                                if isinstance(value, ValueWithPlaceholder)
                            }
                        )
                        # dialogs dismissed before a retry (`dismiss_blocking_dialogs`): one sentence
                        dismissed: list[str] = []
                        # interactions bound themselves by `action.timeout` (see execution.py)
                        success = await execution.execute(
                            self.window,
                            resolved_action,
                            storage=self.storage,
                            prev_snapshot=self._snapshot,
                            verbose=self._verbose,
                            secrets=privacy.replacements,
                            dismissed=dismissed,
                            verify_locator=verify_locator,
                        )
                        if success and dismissed:
                            message = f"{message}. {' '.join(dismissed)}"
                        if not success:
                            # `message` still holds the success-phrased execution_message.
                            message = f"Action '{resolved_action.type}' failed during browser execution"
                        elif isinstance(resolved_action, (GotoAction, GotoNewTabAction)):
                            # a deny, rate-limit or challenge page loads like any other: say what it answered
                            answer = await self.window.main_document_answer()
                            if answer is not None:
                                message = f"{message}. {answer}"

            except (
                NoSnapshotObservedError,
                NoStorageObjectProvidedError,
                InboxActionNotSupportedLocallyError,
                ScrapeIsNotAnActionError,
            ):
                # this should be handled by the caller
                raise
            except InvalidActionError as e:
                success = False
                message = e.dev_message
                exception = e
            except RateLimitError as e:
                success = False
                message = "Rate limit reached. Waiting before retry."
                exception = e
            except asyncio.TimeoutError as e:
                success = False
                message = "Action timed out."
                exception = e
            except NotteBaseError as e:
                if isinstance(e, EvaluateJsResultLimitError):
                    # Saved failures must not own the formatter's recursive frames
                    # and their references to the rejected browser result.
                    e.__traceback__ = None
                # When raise_on_failure is True, we use the dev message to give more details to the user
                success = False
                message = e.dev_message
                exception = e
            except ValidationError as e:
                success = False
                message = (
                    "JSON Schema Validation error: The output format is invalid. "
                    f"Please ensure your response follows the expected schema. Details: {str(e)}"
                )
                exception = e
            # /!\ Never use this except block, it will catch all errors and not be able to raise them
            # If you want an error not to be propagated to the LLM Agent. Define a NotteBaseError with the agent_message field.
            # except Exception as e:

        # What the result, the trajectory, the log line below and the raised error say leaves the session with its
        # vault secrets masked: a page that received one can put it in its URL (which action errors name), in its text
        # (a goto's answer) or in an element a Playwright error quotes. Masked here, whichever code built the text.
        mask = self._text_mask()
        message = mask(message)
        if exception is not None:
            exception = mask_error(exception, mask, self._masked_errors)

        # --------------------------------
        # ------- Step 3: tracing --------
        # --------------------------------
        if config.verbose and resolved_action is not None:
            if success:
                logger.info(f"🌌 action '{resolved_action.type}' executed in browser.")
            else:
                logger.error(f"❌ action '{resolved_action.type}' failed in browser with error: {message}")

        # check if exception should be raised immediately
        if exception is not None and config.raise_condition is RaiseCondition.IMMEDIATELY:
            raise exception

        if resolved_action is None:
            # resolution failed: keep the initial action in the trajectory
            resolved_action = step_action

        if not success and exception is None:
            # Actions that signal failure by returning (a tool returning `success=False`,
            # a controller action returning `False`) carry no exception. Synthesize one
            # before the result is built so the returned result, the trajectory and the
            # raise below all agree on what failed.
            exception = ActionExecutionError(
                action_id=resolved_action.type,
                url=mask(self._window.page.url) if self._window is not None else "",
                reason=message or "unknown",
            )
            # (from masked text)
            self._masked_errors.add(exception)

        execution_result = ExecutionResult(
            # the selector the action was resolved to names the page URL too
            action=_masked_selector(resolved_action, mask),
            success=success,
            message=message,
            data=scraped_data,
            exception=exception,
            started_at=span.started_at,
            ended_at=span.close().ended_at,
        )
        # (masked above: recorded as it is)
        self._mark_masked(execution_result)
        await self.trajectory.append(execution_result)

        _raise_on_failure = raise_on_failure if raise_on_failure is not None else self.default_raise_on_failure
        # Gate on "did the action fail", not "did something throw": after the synthesis
        # above, every failure carries an exception, including the return-style ones
        # that were previously silently swallowed, the way evaluate_js was.
        if _raise_on_failure and exception is not None:
            raise exception
        return execution_result

    # BEGIN GENERATED OVERLOADS: execute (scripts/generate_action_overloads.py)
    @overload
    def execute(self, action: BaseAction, *, raise_on_failure: bool | None = None) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[FormFillActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[GotoActionDict]) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[GotoNewTabActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[CloseTabActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[SwitchTabActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[GoBackActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[GoForwardActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[ReloadActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[WaitActionDict]) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[PressKeyActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[ScrollUpActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[ScrollDownActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[MouseClickActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[MouseMoveActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[MouseDragActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[CaptchaSolveActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[EvaluateJsActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[ClickActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[FillActionDict]) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[MultiFactorFillActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[FallbackFillActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[CheckActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[SelectDropdownOptionActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[UploadFileActionDict]
    ) -> ExecutionResult: ...
    @overload
    def execute(
        self, *, raise_on_failure: bool | None = None, **kwargs: Unpack[DownloadFileActionDict]
    ) -> ExecutionResult: ...

    # END GENERATED OVERLOADS: execute

    def execute(
        self,
        action: BaseAction | None = None,
        *,
        raise_on_failure: bool | None = None,
        **kwargs: Any,
    ) -> ExecutionResult:
        """
        Synchronous version of aexecute, supporting both BaseAction and action fields as kwargs.
        """

        return run_sync(
            self.aexecute(action=action, raise_on_failure=raise_on_failure, **kwargs)  # pyright: ignore [reportArgumentType]
        )

    # raise_on_failure=True (default) -> the evaluated string; failures raise
    @overload
    async def aevaluate_js(self, code: str, *, raise_on_failure: Literal[True] = ...) -> str: ...

    # raise_on_failure=False -> the ExecutionResult envelope, like execute()
    @overload
    async def aevaluate_js(self, code: str, *, raise_on_failure: Literal[False]) -> ExecutionResult: ...

    async def aevaluate_js(self, code: str, *, raise_on_failure: bool = True) -> str | ExecutionResult:
        """
        Evaluate JavaScript on the current page and return its result as a string.

        The result is stringified the way `evaluate_js` records it: objects and
        arrays as JSON, a JS `null` as the string `"null"`. On failure the typed
        exception is raised with the actual JavaScript error; pass
        `raise_on_failure=False` to get the `ExecutionResult` envelope instead.
        """
        result = await self.aexecute(type="evaluate_js", code=code, raise_on_failure=raise_on_failure)
        if not raise_on_failure:
            return result
        if result.data is None:
            # cannot happen with this package's execute path, which always sets
            # data on a successful eval; a typed error beats a stripped assert
            raise EvaluateJsNoDataError()
        return result.data.markdown

    @overload
    def evaluate_js(self, code: str, *, raise_on_failure: Literal[True] = ...) -> str: ...

    @overload
    def evaluate_js(self, code: str, *, raise_on_failure: Literal[False]) -> ExecutionResult: ...

    def evaluate_js(self, code: str, *, raise_on_failure: bool = True) -> str | ExecutionResult:
        """
        Synchronous version of aevaluate_js.
        """
        return run_sync(self.aevaluate_js(code, raise_on_failure=raise_on_failure))

    async def afetch(
        self,
        url: str,
        *,
        method: str = "GET",
        headers: Mapping[str, str] | None = None,
        params: Mapping[str, Any] | None = None,
        json: Any = None,
        data: FetchData | None = None,
        timeout: float | None = None,
        credentials: FetchCredentials = "include",
    ) -> requests.Response:
        """
        Issue an HTTP request from the page the session is on and return the response.

        The request runs inside the browser through `fetch()`, so it carries the
        page's cookies, the session's proxy and the browser's own network
        fingerprint. A relative `url` resolves against the current page, which
        also makes it same-origin; a cross-origin URL is subject to CORS exactly
        as in a browser tab, so `goto` the target origin first. By default
        (`credentials="include"`) the request carries the cookies the browser
        holds for its target, cross-origin too. A cross-origin API that answers
        `Access-Control-Allow-Origin: *` does not let a credentialed request read
        its response: the browser blocks the response and the call fails with
        `TypeError: Failed to fetch`, although a request that needs no preflight
        may already have reached the server and taken effect. Call such public
        APIs with `credentials="omit"`. Redirects are
        followed and the final URL is on `response.url`. The result is a standard
        `requests.Response`: a non-2xx status is returned, not raised, and
        `response.raise_for_status()` raises `requests.HTTPError`. A network
        failure surfaces as the JavaScript error.

        `json` is serialised as the body with an `application/json` content type,
        `data` as a form body when it is a mapping or verbatim when it is a string.
        """
        script = build_fetch_script(
            url,
            method=method,
            headers=headers,
            params=params,
            json_body=json,
            data=data,
            timeout=timeout,
            credentials=credentials,
        )
        return response_from_evaluated(await self.aevaluate_js(script))

    def fetch(
        self,
        url: str,
        *,
        method: str = "GET",
        headers: Mapping[str, str] | None = None,
        params: Mapping[str, Any] | None = None,
        json: Any = None,
        data: FetchData | None = None,
        timeout: float | None = None,
        credentials: FetchCredentials = "include",
    ) -> requests.Response:
        """
        Synchronous version of afetch.
        """
        return run_sync(
            self.afetch(
                url,
                method=method,
                headers=headers,
                params=params,
                json=json,
                data=data,
                timeout=timeout,
                credentials=credentials,
            )
        )

    # response_format provided, raise_on_failure=True (default) -> unwrapped TBaseModel
    @overload
    async def ascrape(
        self,
        *,
        response_format: type[TBaseModel],
        instructions: str | None = None,
        raise_on_failure: Literal[True] = ...,
        **params: Unpack[ScrapeMarkdownParamsDict],
    ) -> TBaseModel: ...

    # response_format provided, raise_on_failure=False -> wrapped StructuredData[TBaseModel]
    @overload
    async def ascrape(
        self,
        *,
        response_format: type[TBaseModel],
        instructions: str | None = None,
        raise_on_failure: Literal[False],
        **params: Unpack[ScrapeMarkdownParamsDict],
    ) -> StructuredData[TBaseModel]: ...

    # instructions only, raise_on_failure=True (default) -> unwrapped BaseModel
    @overload
    async def ascrape(
        self, *, instructions: str, raise_on_failure: Literal[True] = ..., **params: Unpack[ScrapeMarkdownParamsDict]
    ) -> BaseModel: ...

    # instructions only, raise_on_failure=False -> wrapped StructuredData[BaseModel]
    @overload
    async def ascrape(
        self, *, instructions: str, raise_on_failure: Literal[False], **params: Unpack[ScrapeMarkdownParamsDict]
    ) -> StructuredData[BaseModel]: ...

    # markdown catch-all LAST: open Unpack[TypedDict] otherwise swallows every kwargs call under ty
    @overload
    async def ascrape(self, /, *, raise_on_failure: bool = True, **params: Unpack[ScrapeMarkdownParamsDict]) -> str: ...

    @timeit("scrape")
    @track_usage("local.session.scrape")
    async def ascrape(
        self, *, raise_on_failure: bool = True, **params: Unpack[ScrapeParamsDict]
    ) -> StructuredData[BaseModel] | BaseModel | str:
        self._check_event_loop()
        # Extract and convert response_format for the action (store as JSON schema)
        response_format = params.get("response_format")
        instructions = params.get("instructions")
        response_format_schema: dict[str, Any] | None = None
        is_structured_scrape = instructions is not None or response_format is not None
        if response_format is not None:
            response_format_schema = response_format.model_json_schema()

        # Create ScrapeAction for trajectory recording
        scrape_action = ScrapeAction(
            instructions=instructions,
            only_main_content=params.get("only_main_content", False),
            selector=params.get("selector"),
            scrape_links=params.get("scrape_links", True),
            scrape_images=params.get("scrape_images", False),
            ignored_tags=params.get("ignored_tags"),
            response_format=response_format_schema,
        )

        exception: Exception | None = None
        data: DataSpace | None = None
        with TimedSpan.capture() as span:
            try:
                async with profiler.profile("NotteSession._ascrape", service_name="execution"):
                    scrape_params = ScrapeParams.model_validate(params)
                    data = await scrape_page(
                        self.window, scrape_params, get_extractor=self._get_extractor, secrets=self._scrape_secrets()
                    )
            except Exception as e:
                # recorded, returned and raised with the session's vault secrets masked (an error naming the page)
                exception = self._raised(e)
                # Record failure to trajectory
                execution_result = ExecutionResult(
                    action=scrape_action,
                    success=False,
                    message=scrape_action.execution_message(),
                    data=None,
                    exception=exception,
                    started_at=span.started_at,
                    ended_at=span.close().ended_at,
                )
                await self.trajectory.append(execution_result)
                if raise_on_failure:
                    if exception is e:
                        raise
                else:
                    # return meaningful data when exception occurred
                    error_message = f"No markdown available. Exception: {exception}"

                    retval = (  # pyright: ignore [reportUnknownVariableType]
                        StructuredData(success=False, error=error_message, data=None)
                        if is_structured_scrape
                        else error_message
                    )

                    return retval  # pyright: ignore [reportUnknownVariableType]
            if data is None:
                # the error that replaces one whose text cannot be masked (`_raised`), raised outside the `except`,
                # which would chain it to the error it replaces
                assert exception is not None
                raise exception

        # Record to trajectory
        execution_result = ExecutionResult(
            action=scrape_action,
            # success is True if structured_scrape_failed is False, otherwise False
            success=not data.structured_scrape_failed if is_structured_scrape else True,
            message=scrape_action.execution_message(),
            data=data,
            exception=data.structured_scrape_exception if is_structured_scrape else None,
            started_at=span.started_at,
            ended_at=span.close().ended_at,
        )
        await self.trajectory.append(execution_result)

        # Return data
        if is_structured_scrape:
            if data.structured is None:
                raise ScrapeFailedError("Failed to extract structured data")
            if raise_on_failure:  # the following line raises ScrapeFailedError if failed
                return data.structured.get()
            if isinstance(data.structured.data, RootModel):
                data.structured.data = data.structured.data.root  # type: ignore[attr-defined]
            return data.structured
        return data.markdown

    def _scrape_secrets(self) -> Mapping[str, str]:
        """The vault secrets a scrape masks (value -> placeholder): those the session typed, also with a vault it no
        longer has (the page can still show them), and those of its vault. The typed ones are read when the scrape
        masks, not when it starts: a fill running meanwhile records its values before typing them."""
        vault = {} if self.vault is None else self.vault.get_replacement_map()
        return ChainMap(self._act_history.privacy.secrets, vault)

    def _text_mask(self) -> Callable[[str], str]:
        """What masks the session's vault secrets (`_scrape_secrets`) in a text about the page: as typed, HTML-escaped
        or URL-quoted anywhere (a URL), and as the page reformatted it."""
        return document_mask(self._scrape_secrets())

    def _mask_text(self, text: str) -> str:
        return self._text_mask()(text)

    @property
    def trajectory(self) -> Trajectory:
        return self._trajectory

    @trajectory.setter
    def trajectory(self, trajectory: Trajectory) -> None:
        # every result recorded, by the session, a subclass or act, is masked before a callback or the record reads it
        trajectory.prepare = self._prepared
        self._trajectory: Trajectory = trajectory

    def _prepared(self, element: TrajectoryHoldee) -> TrajectoryHoldee:
        return self._masked_result(element) if isinstance(element, ExecutionResult) else element

    def _masked_result(self, result: ExecutionResult) -> ExecutionResult:
        """`result` with the session's vault secrets masked in what it says (`_aexecute_impl`), in place and once:
        the trajectory holds the same result."""
        reference = self._masked_results.get(id(result))
        if (reference is not None and reference() is result) or not self._scrape_secrets():
            return result
        mask = self._text_mask()
        result.message = mask(result.message)
        result.action = _masked_selector(result.action, mask)
        structured = result.data.structured if result.data is not None else None
        if structured is not None and structured.error:
            # an extraction's error, which `StructuredData.get` raises (`ascrape`): the same object is returned
            structured.error = mask(structured.error)
        if result.exception is not None:
            result.exception = cast(Exception, mask_error(result.exception, mask, self._masked_errors))
            result.exception_detail = SerializedError.from_exception(result.exception)
        self._mark_masked(result)
        return result

    def _mark_masked(self, result: ExecutionResult) -> None:
        key = id(result)
        self._masked_results[key] = weakref.ref(result, lambda _gone: self._masked_results.pop(key, None))

    def _raised(self, error: Exception) -> Exception:
        """`error`, about to leave the session, with its vault secrets masked (`mask_error`): the error itself, or the
        `NotteBaseError` that replaces one whose text cannot be masked, raised from its masked chain."""
        secrets = self._scrape_secrets()
        if not secrets:
            return error
        return cast(Exception, mask_error(error, document_mask(secrets), self._masked_errors))

    def _get_extractor(self) -> StructuredExtractor:
        # Resolved on first structured scrape so that sessions never load an LLM unless they need one.
        if self._extractor is None:
            self._extractor = default_extractor()
        return self._extractor

    # response_format provided, raise_on_failure=True (default) -> unwrapped TBaseModel
    @overload
    def scrape(
        self,
        *,
        response_format: type[TBaseModel],
        instructions: str | None = None,
        raise_on_failure: Literal[True] = ...,
        **params: Unpack[ScrapeMarkdownParamsDict],
    ) -> TBaseModel: ...

    # response_format provided, raise_on_failure=False -> wrapped StructuredData[TBaseModel]
    @overload
    def scrape(
        self,
        *,
        response_format: type[TBaseModel],
        instructions: str | None = None,
        raise_on_failure: Literal[False],
        **params: Unpack[ScrapeMarkdownParamsDict],
    ) -> StructuredData[TBaseModel]: ...

    # instructions only, raise_on_failure=True (default) -> unwrapped BaseModel as dict
    @overload
    def scrape(
        self, *, instructions: str, raise_on_failure: Literal[True] = ..., **params: Unpack[ScrapeMarkdownParamsDict]
    ) -> dict[str, Any]: ...

    # instructions only, raise_on_failure=False -> wrapped StructuredData[BaseModel]
    @overload
    def scrape(
        self, *, instructions: str, raise_on_failure: Literal[False], **params: Unpack[ScrapeMarkdownParamsDict]
    ) -> StructuredData[BaseModel]: ...

    # markdown catch-all LAST: open Unpack[TypedDict] otherwise swallows every kwargs call under ty
    @overload
    def scrape(self, /, *, raise_on_failure: bool = True, **params: Unpack[ScrapeMarkdownParamsDict]) -> str: ...

    def scrape(
        self, *, raise_on_failure: bool = True, **params: Unpack[ScrapeParamsDict]
    ) -> StructuredData[BaseModel] | BaseModel | dict[str, Any] | str:
        return run_sync(self.ascrape(raise_on_failure=raise_on_failure, **params))

    @timeit("reset")
    @track_usage("local.session.reset")
    @override
    async def areset(self) -> None:
        self._check_event_loop()
        if config.verbose:
            logger.info("🌊 Resetting environment...")
        self.trajectory = Trajectory()
        self.snapshot = None
        # the actions of the previous browser session are not this one's history. With `keep_alive` the browser
        # (and the values typed in it) stays open: keep masking the protected values, which the page may show
        self._act_history = ActHistory(privacy=self._act_history.privacy) if self._keep_alive else ActHistory()
        # reset the window
        await super().areset()

    @override
    def reset(self) -> None:
        _ = run_sync(self.areset())

    def _resolve_decider(self, decider: Decider | None) -> Decider:
        if decider is not None:
            return decider
        if self._decider is None:
            self._decider = default_decider()
        return self._decider

    def _release_decider(self) -> None:
        # only the decider this session resolved: deciders passed with `decider=` belong to the caller
        decider, self._decider = self._decider, None
        if decider is not None:
            close_decider(decider)

    @track_usage("local.session.act")
    async def aact(
        self,
        instruction: str,
        *,
        variables: Mapping[str, str] | None = None,
        dry_run: bool = False,
        min_confidence: float = 0.0,
        observation: Observation | None = None,
        raise_on_failure: bool | None = None,
        decider: Decider | None = None,
    ) -> ActResult:
        """Carry out one step of a natural-language instruction: observe, pick one action, execute it.

        ```python
        result = await session.aact("accept the cookies")
        result = await session.aact("type {{email}} in the email field", variables={"email": "jane@example.com"})
        ```

        A decider answers which operation (click, type, select, scroll, ...) and which element advance
        the instruction (see `notte_core.act`). By default TypeSafe's Jev model decides, through OpenRouter
        (`OPENROUTER_API_KEY`) or on TypeSafe (`TYPESAFE_API_KEY`); `NOTTE_ACT_DECIDER=llm` selects an LLM, and
        `decider=` overrides both. Field values are
        written by a small LLM; `{{name}}` in them is replaced by `variables[name]` after the model
        call, so variable values never reach a model. With a vault, credential fields get the vault
        placeholders, replaced by the secrets at execution.

        Args:
            instruction: what to do, e.g. "search for running shoes".
            variables: values for `{{name}}` placeholders in typed text.
            dry_run: choose the action but do not run it (`status="proposed"`).
            min_confidence: below this decider confidence, nothing runs (`status="blocked"`).
            observation: optional observation for read-only decisions; executable decisions refresh it first.
            raise_on_failure: raise `NoActionFoundError` when blocked, and the execution error when the
                action fails. Defaults to the session's `raise_on_failure`.
            decider: decider to use for this call.

        Returns:
            ActResult: `status` (`executed`, `proposed`, `done`, `blocked`, `stale`), the `action`, its
            `execution`, the decider's `confidence` / `probabilities` and per-step `timings`.
        """
        self._check_event_loop()
        return await run_act(
            LocalActDriver(self, capture_signatures=not dry_run),
            self._resolve_decider(decider),
            self._act_history,
            instruction,
            variables=variables,
            dry_run=dry_run,
            min_confidence=min_confidence,
            observation=observation,
            raise_on_failure=self.default_raise_on_failure if raise_on_failure is None else raise_on_failure,
        )

    def act(
        self,
        instruction: str,
        *,
        variables: Mapping[str, str] | None = None,
        dry_run: bool = False,
        min_confidence: float = 0.0,
        observation: Observation | None = None,
        raise_on_failure: bool | None = None,
        decider: Decider | None = None,
    ) -> ActResult:
        """Synchronous version of `aact`: carry out one step of a natural-language instruction."""
        return run_sync(
            self.aact(
                instruction,
                variables=variables,
                dry_run=dry_run,
                min_confidence=min_confidence,
                observation=observation,
                raise_on_failure=raise_on_failure,
                decider=decider,
            )
        )

    @track_usage("local.session.choose")
    async def achoose(
        self,
        question: str,
        options: Sequence[str] | Mapping[str, str],
        *,
        observation: Observation | None = None,
        decider: Decider | None = None,
    ) -> Choice:
        """Pick one of `options` about the current page, with a probability per option.

        ```python
        choice = await session.achoose("Which plan is selected?", ["free", "pro", "enterprise"])
        choice.choice, choice.probabilities["pro"], choice.confidence
        ```

        `options` is a list of options, or a mapping from option key to a description of the option.
        """
        self._check_event_loop()
        return await run_choose(
            LocalActDriver(self, capture_signatures=False),
            self._resolve_decider(decider),
            self._act_history,
            question,
            options,
            observation=observation,
        )

    def choose(
        self,
        question: str,
        options: Sequence[str] | Mapping[str, str],
        *,
        observation: Observation | None = None,
        decider: Decider | None = None,
    ) -> Choice:
        """Synchronous version of `achoose`: pick one of `options` about the current page."""
        return run_sync(self.achoose(question, options, observation=observation, decider=decider))

    @track_usage("local.session.check")
    async def acheck(
        self, question: str, *, observation: Observation | None = None, decider: Decider | None = None
    ) -> float:
        """The probability (0 to 1) that a yes/no question holds on the current page.

        ```python
        if await session.acheck("Is the user logged in?") > 0.8:
            ...
        ```
        """
        self._check_event_loop()
        return await run_check(
            LocalActDriver(self, capture_signatures=False),
            self._resolve_decider(decider),
            self._act_history,
            question,
            observation=observation,
        )

    def check(self, question: str, *, observation: Observation | None = None, decider: Decider | None = None) -> float:
        """Synchronous version of `acheck`: the probability that a yes/no question holds on the current page."""
        return run_sync(self.acheck(question, observation=observation, decider=decider))
