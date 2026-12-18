import asyncio
from collections.abc import Awaitable, Callable, Collection
from contextlib import suppress
from typing import ClassVar, TypedDict, cast

from notte_core.actions import (
    BaseAction,
    FallbackFillAction,
    FillAction,
    FormFillAction,
    MultiFactorFillAction,
    SelectDropdownOptionAction,
)
from notte_core.config import BrowserBackend, config
from notte_core.credentials.base import (
    CARD_FIELDS,
    BaseVault,
    CredentialField,
    LocatorAttributes,
    normalize_origin,
    validate_credential_frame_origins,
)
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.errors import CrossOriginCredentialError
from notte_core.snapshot import BrowserSnapshot
from typing_extensions import override

from notte_browser.driver import CDPSession, ElementHandle, Error, Frame, Locator, Page, error_types
from notte_browser.driver import TimeoutError as PlaywrightTimeoutError
from notte_browser.window import ScreenshotMask

_DRIVER_ERRORS = error_types()
_INHERITED_ORIGIN_URLS = frozenset({"", "about:blank", "about:srcdoc"})
_ELEMENT_FILL_ACTIONS = (FillAction, FallbackFillAction, MultiFactorFillAction, SelectDropdownOptionAction)


def _is_inherited_origin_url(url: str) -> bool:
    return url.split("#", 1)[0].split("?", 1)[0].lower() in _INHERITED_ORIGIN_URLS


def _url_origin(url: str) -> str | None:
    if url.startswith("blob:"):
        return normalize_origin(url.removeprefix("blob:"))
    return normalize_origin(url)


class _CdpFrameInfo(TypedDict, total=False):
    id: str
    url: str
    urlFragment: str
    name: str


class _CdpFrameTreeNode(TypedDict, total=False):
    frame: _CdpFrameInfo
    childFrames: list["_CdpFrameTreeNode"]


class _CdpRemoteResult(TypedDict, total=False):
    value: str


_CdpValue = _CdpFrameTreeNode | _CdpRemoteResult | int


async def _cdp_send(
    cdp: CDPSession, method: str, params: dict[str, str | int | bool] | None = None
) -> dict[str, _CdpValue]:
    if params is None:
        return cast("dict[str, _CdpValue]", await cdp.send(method))  # pyright: ignore[reportUnknownMemberType]
    return cast("dict[str, _CdpValue]", await cdp.send(method, params))  # pyright: ignore[reportUnknownMemberType]


def _matching_cdp_frame_ids(tree: _CdpFrameTreeNode, frame_url: str, frame_name: str) -> list[str]:
    """Collect CDP frame IDs in `tree` matching `frame_url` (and `frame_name` when set)."""
    matches: list[str] = []
    stack: list[_CdpFrameTreeNode] = [tree]
    while stack:
        node = stack.pop()
        info = node.get("frame")
        if info is not None:
            fid = info.get("id")
            url = f"{info.get('url', '')}{info.get('urlFragment', '')}"
            name = info.get("name", "")
            url_matches = url == frame_url or (url == "" and frame_url.split("#", 1)[0].lower() == "about:blank")
            name_matches = not frame_name or name == frame_name
            if isinstance(fid, str) and url_matches and name_matches:
                matches.append(fid)
        for child in node.get("childFrames", ()):
            stack.append(child)
    return matches


async def _isolated_frame_origin(frame: Frame) -> str | None:
    """Read a frame's effective origin from an isolated JS world, failing closed if unavailable.

    On Patchright, `frame.evaluate` runs in an isolated world by default. On stock Playwright, `frame.evaluate`
    runs in the page's main world (where page JS can spoof `window.origin`), so we create a CDP isolated world.
    """
    if config.browser_backend == BrowserBackend.PATCHRIGHT:
        try:
            js_origin: str = await frame.evaluate("() => window.origin")
        except _DRIVER_ERRORS:
            return None
        return normalize_origin(js_origin)

    cdp: CDPSession | None = None
    own_session = False
    current_frame: Frame | None = frame
    while True:
        target: Frame | Page = current_frame if current_frame is not None else frame.page
        try:
            cdp = await frame.page.context.new_cdp_session(target)
            own_session = target is frame
            break
        except _DRIVER_ERRORS:
            if current_frame is not None:
                current_frame = current_frame.parent_frame
            else:
                return None

    try:
        tree_resp = await _cdp_send(cdp, "Page.getFrameTree")
        root = tree_resp.get("frameTree")
        if not isinstance(root, dict):
            return None
        root_node = cast(_CdpFrameTreeNode, root)
        if own_session:
            root_frame = root_node.get("frame")
            fid = root_frame.get("id") if root_frame is not None else None
            frame_ids = [fid] if isinstance(fid, str) else []
        else:
            frame_ids = _matching_cdp_frame_ids(root_node, frame.url, frame.name)
        if not frame_ids:
            return None

        verified: str | None = None
        for fid in frame_ids:
            world = await _cdp_send(
                cdp, "Page.createIsolatedWorld", {"frameId": fid, "worldName": "notte-origin-check"}
            )
            ctx_id = world.get("executionContextId")
            if not isinstance(ctx_id, int):
                return None
            eval_resp = await _cdp_send(
                cdp,
                "Runtime.evaluate",
                {"contextId": ctx_id, "expression": "window.origin", "returnByValue": True},
            )
            result = eval_resp.get("result")
            raw_origin = cast(_CdpRemoteResult, result).get("value") if isinstance(result, dict) else None
            origin = normalize_origin(raw_origin) if isinstance(raw_origin, str) else None
            if origin is None:
                return None
            if verified is None:
                verified = origin
            elif verified != origin:
                return None
        return verified
    except _DRIVER_ERRORS:
        return None
    finally:
        try:
            await cdp.detach()
        except _DRIVER_ERRORS:
            pass


async def _frame_origin(frame: Frame) -> str:
    """Resolve the verified origin of a child frame, failing closed (`'null'`) on sandboxed or inaccessible frames.

    Combines browser-reported `frame.url` and the parent-frame `sandbox` attribute (unspoofable by iframe JS)
    with an isolated-world `window.origin` cross-check (catches HTTP `Content-Security-Policy: sandbox` headers).
    """
    try:
        owner = await frame.frame_element()
    except Error:
        return "null"
    try:
        sandbox = await owner.get_attribute("sandbox")
    except Error:
        return "null"
    finally:
        with suppress(Error):
            await owner.dispose()

    if sandbox is not None and "allow-same-origin" not in sandbox.lower().split():
        return "null"

    url = frame.url
    if _is_inherited_origin_url(url):
        ancestor = frame.parent_frame
        while ancestor is not None and _is_inherited_origin_url(ancestor.url):
            ancestor = ancestor.parent_frame
        url_origin = _url_origin(ancestor.url) if ancestor is not None else None
    else:
        url_origin = _url_origin(url)

    if url_origin is None:
        return "null"

    isolated_origin = await _isolated_frame_origin(frame)
    if isolated_origin != url_origin:
        return "null"
    return url_origin


async def element_frame_origins(element: ElementHandle) -> tuple[str, ...]:
    """Verified origins of the frame owning `element` and each iframe ancestor up to (excluding) the main frame.

    Returns `()` when the element lives in the top-level document, or `('null',)` if the frame cannot be determined.
    """
    try:
        frame = await element.owner_frame()
    except Error:
        return ("null",)

    if frame is None:
        return ("null",)
    if frame.parent_frame is None:
        return ()

    origins: list[str] = []
    current: Frame = frame
    while current.parent_frame is not None:
        origins.append(await _frame_origin(current))
        current = current.parent_frame
    return tuple(origins)


async def locator_frame_origins(locator: Locator) -> tuple[str, ...]:
    """Verified origins of the frame owning `locator` and each iframe ancestor up to (excluding) the main frame."""
    try:
        element = await locator.element_handle()
    except Error:
        return ("null",)
    try:
        return await element_frame_origins(element)
    finally:
        with suppress(Error):
            await element.dispose()


def _verify_top_level_origin(cred_key: str, lookup_url: str, current_page_url: str) -> None:
    expected_top_origin = normalize_origin(lookup_url)
    if expected_top_origin is not None:
        current_top_origin = normalize_origin(current_page_url) or "null"
        if current_top_origin != expected_top_origin:
            raise CrossOriginCredentialError(
                cred_key=cred_key,
                page_origin=expected_top_origin,
                frame_origin=current_top_origin,
                in_iframe=False,
            )
    elif current_page_url != lookup_url:
        raise CrossOriginCredentialError(
            cred_key=cred_key,
            page_origin=lookup_url if lookup_url == "about:blank" else "null",
            frame_origin=normalize_origin(current_page_url) or "null",
            in_iframe=False,
        )


def verify_form_fill_origin(action: FormFillAction, current_page_url: str) -> None:
    """Verify every resolved login credential in a `FormFillAction` matches the current top-level page origin.

    Prevents reusing a resolved `FormFillAction` after navigating to another origin; `CARD_FIELDS` (whose
    `source_url` is `None`) remain exempt.
    """
    for value in action.value.values():
        if not isinstance(value, ValueWithPlaceholder):
            continue
        cred_class = CredentialField.from_placeholder(value.placeholder_value)
        if cred_class is None or cred_class in CARD_FIELDS:
            continue
        if value.source_url is not None:
            _verify_top_level_origin(cred_class.alias, value.source_url, current_page_url)


def _make_single_credential_verifier(
    cred_key: str,
    lookup_url: str,
    allowed_iframe_origins: Collection[str],
) -> Callable[[Locator], Awaitable[ElementHandle]]:
    async def verify(locator: Locator) -> ElementHandle:
        element = await locator.element_handle()
        try:
            _verify_top_level_origin(cred_key, lookup_url, locator.page.url)
            frame_origins = await element_frame_origins(element)
            if frame_origins:
                validate_credential_frame_origins(
                    cred_key=cred_key,
                    page_url=lookup_url,
                    frame_origins=frame_origins,
                    allowed_iframe_origins=allowed_iframe_origins,
                )
        except BaseException:
            with suppress(Error):
                await element.dispose()
            raise
        return element

    return verify


def make_form_fill_field_verifiers(
    action: FormFillAction,
    allowed_iframe_origins: Collection[str],
    fallback_page_url: str,
) -> dict[str, Callable[[Locator], Awaitable[ElementHandle]]]:
    """Return per-field pre-fill verifiers for every login credential in a `FormFillAction`.

    Each verifier resolves and checks the target `ElementHandle` right before writing so navigation during
    multi-field form filling cannot route a credential to another document. `CARD_FIELDS` remain exempt.
    """
    verifiers: dict[str, Callable[[Locator], Awaitable[ElementHandle]]] = {}
    for field_name, value in action.value.items():
        if not isinstance(value, ValueWithPlaceholder):
            continue
        cred_class = CredentialField.from_placeholder(value.placeholder_value)
        if cred_class is None or cred_class in CARD_FIELDS:
            continue
        verifiers[field_name] = _make_single_credential_verifier(
            cred_class.alias, value.source_url or fallback_page_url, allowed_iframe_origins
        )
    return verifiers


def make_credential_locator_verifier(
    action: BaseAction,
    allowed_iframe_origins: Collection[str],
    fallback_page_url: str,
) -> Callable[[Locator], Awaitable[ElementHandle]] | None:
    """Return a pre-fill verifier for login credentials that binds execution to the verified `ElementHandle`.

    Verifies exact origin equality for the top-level page against the URL the credential was originally resolved
    for (`ValueWithPlaceholder.source_url`), and checks the element's full iframe ancestor chain against the
    same-origin / same-site HTTPS / allowlist policy. Credit card fields (`CARD_FIELDS`) are exempt.
    """
    if not isinstance(action, _ELEMENT_FILL_ACTIONS) or not isinstance(action.value, ValueWithPlaceholder):
        return None
    cred_class = CredentialField.from_placeholder(action.value.placeholder_value)
    if cred_class is None or cred_class in CARD_FIELDS:
        return None

    return _make_single_credential_verifier(
        cred_class.alias, action.value.source_url or fallback_page_url, allowed_iframe_origins
    )


class VaultSecretsScreenshotMask(ScreenshotMask):
    DEFAULT_MASK_TIMEOUT_S: ClassVar[float] = 5.0

    def __init__(self, vault: BaseVault, *, mask_timeout_s: float = DEFAULT_MASK_TIMEOUT_S) -> None:
        self.vault: BaseVault = vault
        self.mask_timeout_s: float = mask_timeout_s

    @override
    async def mask(self, page: Page) -> list[Locator]:
        hidden_values = set(self.vault.get_replacement_map())
        if len(hidden_values) == 0:
            return []

        locators: list[Locator] = []
        try:
            async with asyncio.timeout(self.mask_timeout_s):
                for frame in page.frames:
                    if frame.parent_frame is not None and frame.is_detached():
                        continue
                    input_locator = frame.locator("input")
                    try:
                        # Read values without sending tracked secrets into frame JS (main-world JS on stock Playwright).
                        values: list[str] = await input_locator.evaluate_all(
                            "elements => elements.map(el => typeof el.value === 'string' ? el.value : '')"
                        )
                    except PlaywrightTimeoutError:
                        raise
                    except Error:
                        if frame.parent_frame is not None and frame.is_detached():
                            continue
                        raise
                    locators.extend(input_locator.nth(i) for i, val in enumerate(values) if val in hidden_values)
        except TimeoutError as exc:
            raise PlaywrightTimeoutError(f"Timed out masking vault secrets after {self.mask_timeout_s}s") from exc
        return locators


async def resolve_vault_action(
    action: BaseAction,
    vault: BaseVault,
    snapshot: BrowserSnapshot,
    locate: Callable[[BaseAction], Awaitable[Locator | None]],
) -> BaseAction:
    """Substitute validated credentials, retaining locator metadata and masked values."""
    if isinstance(action, FormFillAction):
        attrs = LocatorAttributes(type=None, autocomplete=None, outerHTML=None)
        return await vault.replace_credentials(action, attrs, snapshot)

    locator = await locate(action)
    attrs = LocatorAttributes(type=None, autocomplete=None, outerHTML=None)
    if locator is not None:
        attrs = LocatorAttributes(
            type=await locator.get_attribute("type"),
            autocomplete=await locator.get_attribute("autocomplete"),
            outerHTML=await locator.evaluate("el => el.outerHTML"),
            frame_origins=await locator_frame_origins(locator),
        )
    return await vault.replace_credentials(action, attrs, snapshot)
