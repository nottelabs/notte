import asyncio
import json
import math
import secrets
from collections.abc import Awaitable, Callable, Collection
from contextlib import suppress
from io import BytesIO
from typing import ClassVar, TypeAlias, TypedDict, cast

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
    FORM_FILL_CREDENTIAL_KEYS,
    BaseVault,
    CredentialField,
    LocatorAttributes,
    normalize_origin,
    validate_credential_frame_origins,
    validate_credential_transport,
)
from notte_core.credentials.matching import SecretMatcher
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.errors import (
    CredentialFieldValidationError,
    CrossOriginCredentialError,
    FormFillCredentialKeyError,
)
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


_JsonScalar: TypeAlias = str | int | float | bool | None
_JsonValue: TypeAlias = "_JsonScalar | list[_JsonValue] | dict[str, _JsonValue]"


class _CdpRemoteResult(TypedDict, total=False):
    value: _JsonValue


_CdpValue: TypeAlias = _CdpFrameTreeNode | _CdpRemoteResult | int | dict[str, _JsonValue]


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
    else:
        # Login credentials are only resolved for http(s) pages: a credential bound to any other URL
        # (file:, data:, about:, an extension page) is never filled, even back on that same URL.
        raise CrossOriginCredentialError(
            cred_key=cred_key,
            page_origin="null",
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


# A pre-fill check of the located element. It returns the verified `ElementHandle` a login credential is written
# into, or None once it has checked a card value's transport: the card is then typed through the ordinary fill path.
CredentialLocatorVerifier: TypeAlias = Callable[[Locator], Awaitable[ElementHandle | None]]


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
            validate_credential_transport(cred_key, locator.page.url, frame_origins)
        except BaseException:
            with suppress(Error):
                await element.dispose()
            raise
        return element

    return verify


def _make_card_transport_verifier(cred_key: str) -> Callable[[Locator], Awaitable[None]]:
    """Check, right before typing, that a card value goes into an https (or local http) page and frame chain.

    Card details are vault-global and may go into cross-origin payment iframes, so only the transport is checked:
    the page can have navigated to an `http://` document since the card was resolved.
    """

    async def verify(locator: Locator) -> None:
        element = await locator.element_handle()
        try:
            validate_credential_transport(cred_key, locator.page.url, await element_frame_origins(element))
        finally:
            with suppress(Error):
                await element.dispose()

    return verify


# The attributes a credential field's check reads, from one element at once: its type, autocomplete and markup, and
# the text of each of its labels (`<label for>` or a wrapping `<label>`, then `aria-labelledby`), each on its own
_FIELD_KIND_ATTRIBUTES_JS = """el => {
    const text = (node) => String(node.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 200);
    const labels = Array.from(el.labels || [], text);
    const root = el.getRootNode();
    for (const id of String(el.getAttribute('aria-labelledby') || '').split(/\\s+/)) {
        const node = id && typeof root.getElementById === 'function' ? root.getElementById(id) : null;
        if (node) labels.push(text(node));
    }
    return [el.getAttribute('type'), el.getAttribute('autocomplete'), el.outerHTML, labels.filter(Boolean)];
}"""


def _check_field_kind(
    cred_class: type[CredentialField], verify: CredentialLocatorVerifier
) -> CredentialLocatorVerifier:
    """`verify`, then a check that the element the value goes into is a field of the credential's kind.

    A form fill finds each key's element by selectors and label text, which can land on another kind of input (a
    text input named `current_password_hint`, a `gift_card_number`): the element is validated as a single fill's is
    (`CredentialField.validate_element`) before anything is typed into it, its labels counting as its name.
    """

    async def verified(locator: Locator) -> ElementHandle | None:
        handle = await verify(locator)
        # the verified handle the value is written into, else the element the locator resolves to now. Its
        # attributes are read in one call, so they never mix two elements of a page that re-renders the field.
        checked = handle
        try:
            if checked is None:
                checked = await locator.element_handle()
            found: tuple[str | None, str | None, str, list[str]] = tuple(
                await checked.evaluate(_FIELD_KIND_ATTRIBUTES_JS)
            )
            element_type, autocomplete, outer_html, labels = found
            attrs = LocatorAttributes(
                type=element_type, autocomplete=autocomplete, outerHTML=outer_html, labels=tuple(labels)
            )
            placeholder = cred_class.placeholder_value
            if not cred_class(value=placeholder).validate_element(attrs):
                raise CredentialFieldValidationError(placeholder, cred_class.alias, attrs.type, attrs.outerHTML)
        except BaseException:
            if handle is not None:
                with suppress(Error):
                    await handle.dispose()
            raise
        finally:
            if handle is None and checked is not None:
                with suppress(Error):
                    await checked.dispose()
        return handle

    return verified


def make_form_fill_field_verifiers(
    action: FormFillAction,
    allowed_iframe_origins: Collection[str],
    fallback_page_url: str,
) -> dict[str, CredentialLocatorVerifier]:
    """Return per-field pre-fill verifiers for every vault value in a `FormFillAction`.

    Each verifier checks the target element right before writing so navigation during multi-field form filling
    cannot route a credential to another document: a login credential is bound to its verified `ElementHandle`, a
    card value (`CARD_FIELDS`, any origin) only has its page's transport checked. Every element must then be a field
    of its credential's kind, and a vault value under a form fill key of another kind fails before anything is typed.
    """
    verifiers: dict[str, CredentialLocatorVerifier] = {}
    for field_name, value in action.value.items():
        if not isinstance(value, ValueWithPlaceholder):
            continue
        cred_class = CredentialField.from_placeholder(value.placeholder_value)
        if cred_class is None:
            continue
        allowed_keys = FORM_FILL_CREDENTIAL_KEYS.get(cred_class, frozenset())
        if field_name not in allowed_keys:
            raise FormFillCredentialKeyError(cred_class.alias, field_name, allowed_keys)
        verifier: CredentialLocatorVerifier
        if cred_class in CARD_FIELDS:
            verifier = _make_card_transport_verifier(cred_class.alias)
        else:
            verifier = _make_single_credential_verifier(
                cred_class.alias, value.source_url or fallback_page_url, allowed_iframe_origins
            )
        verifiers[field_name] = _check_field_kind(cred_class, verifier)
    return verifiers


def make_credential_locator_verifier(
    action: BaseAction,
    allowed_iframe_origins: Collection[str],
    fallback_page_url: str,
) -> CredentialLocatorVerifier | None:
    """Return a pre-fill verifier for a vault value, run on the located element right before typing.

    For login credentials it binds execution to the verified `ElementHandle`: it verifies exact origin equality for
    the top-level page against the URL the credential was originally resolved for (`ValueWithPlaceholder.source_url`),
    and checks the element's full iframe ancestor chain against the same-origin / same-site HTTPS / allowlist policy.
    Credit card fields (`CARD_FIELDS`) may go into any origin; for them it only checks that the page and every frame
    of the chain are https (or local http), and returns no handle.
    """
    if not isinstance(action, _ELEMENT_FILL_ACTIONS) or not isinstance(action.value, ValueWithPlaceholder):
        return None
    cred_class = CredentialField.from_placeholder(action.value.placeholder_value)
    if cred_class is None:
        return None
    if cred_class in CARD_FIELDS:
        return _make_card_transport_verifier(cred_class.alias)

    return _make_single_credential_verifier(
        cred_class.alias, action.value.source_url or fallback_page_url, allowed_iframe_origins
    )


_MaskBox: TypeAlias = tuple[float, float, float, float]
_ViewportMetrics: TypeAlias = tuple[float, float, float, float, float]
_InputReading: TypeAlias = tuple[str, _MaskBox | None]
_MASK_COLOR = (255, 0, 255)

# Every element that can show text the vault typed: form fields and rich-text editors. `:read-write` matches every
# element the browser lets the user edit (`isContentEditable`, which the fill path checks), also without a
# `contenteditable` attribute, as under `document.designMode = "on"`. It also matches an editor's editable children,
# which get no box of their own (`_EDITOR_CHILD_SELECTOR`).
_MASKABLE_SELECTOR = "input, textarea, [contenteditable], :read-write"
# An editable child of an editor, in the same DOM tree. Its editor holds its text and is masked up to the editor's own
# clip, which the child's box ignores: a child scrolled out of a short editor would cover the controls below it. A
# child keeps its box when its editor lays out none (`display: contents`). Only
# the isolated-world walk applies this, through the native `matches`: Playwright's selector engine treats a shadow
# host as the parent of its shadow root's children, so it would also skip an editor at the top of a shadow root,
# whose text the host does not hold. Under designMode the one editor left is `<html>`.
_EDITOR_CHILD_SELECTOR = ":read-write > :read-write"
# The text an element shows: a form field's value, or the text content of an editable element.
_ELEMENT_TEXT_JS = "(el => typeof el.value === 'string' ? el.value : el.textContent || '')"

_EVAL_ALL_READ_INPUTS_JS = (
    "elements => elements.map(el => {"
    " const r = el.getBoundingClientRect();"
    f" return [{_ELEMENT_TEXT_JS}(el), r.left, r.top, r.width, r.height];"
    "})"
)

# Lengths in a computed style value, in px, and whether an element clips what it draws on each axis: its overflow clips
# (`hidden`, `auto`, `scroll`, or `clip` without an `overflow-clip-margin`, which draws past the box) and it holds no
# positioned content (`absolute`, `fixed`), which can escape the clip. Ancestors' clips are never applied: positioned
# content escapes them too, so a larger mask is kept. Reads go through the prototypes: a `<form>`'s named controls
# shadow its own properties and methods.
_CLIP_JS = r"""const pxLengths = (value) => {
        const out = [];
        for (const m of String(value || '').matchAll(/(-?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)px/gi)) {
            out.push(Math.abs(parseFloat(m[1])));
        }
        return out;
    };
    const pxSum = (value) => pxLengths(value).reduce((a, b) => a + b, 0);
    const ownClip = (el, style) => {
        const clipMargin = pxSum(style.overflowClipMargin);
        const clips = (overflow) => overflow !== 'visible' && !(overflow === 'clip' && clipMargin > 0);
        let clipsX = clips(style.overflowX);
        let clipsY = clips(style.overflowY);
        if (clipsX || clipsY) {
            // its descendants, open shadow roots included: a positioned element of a shadow root escapes it too
            const get = (proto, name) => Object.getOwnPropertyDescriptor(proto, name).get;
            const firstChild = get(Element.prototype, 'firstElementChild');
            const nextSibling = get(Element.prototype, 'nextElementSibling');
            const shadowRoot = get(Element.prototype, 'shadowRoot');
            const fragmentFirstChild = get(DocumentFragment.prototype, 'firstElementChild');
            const stack = [];
            const pushChildren = (node) => {
                for (let c = firstChild.call(node); c; c = nextSibling.call(c)) stack.push(c);
                const shadow = shadowRoot.call(node);
                if (shadow) for (let c = fragmentFirstChild.call(shadow); c; c = nextSibling.call(c)) stack.push(c);
            };
            pushChildren(el);
            while (stack.length > 0) {
                const d = stack.pop();
                const position = getComputedStyle(d).position;
                if (position === 'absolute' || position === 'fixed') return [false, false];
                pushChildren(d);
            }
        }
        return [clipsX, clipsY];
    };"""

# The extent of the text an editable element renders, in viewport coordinates, or null when it renders none. Its text can
# overflow its box (`overflow: visible`), so the extent can be larger than the box. On each axis where the element
# clips its own overflow (`ownClip`), the extent is cut to its box, so a scrolled editor's hidden text does not cover the
# page around it.
_VISIBLE_TEXT_EXTENT_JS = (
    _CLIP_JS
    + """
    const visibleTextExtent = (el) => {
        const range = document.createRange();
        Range.prototype.selectNodeContents.call(range, el);
        const t = Range.prototype.getBoundingClientRect.call(range);
        if (!(t.width > 0 && t.height > 0)) return null;
        let left = t.left, top = t.top, right = t.right, bottom = t.bottom;
        const [clipsX, clipsY] = ownClip(el, getComputedStyle(el));
        if (clipsX || clipsY) {
            const box = Element.prototype.getBoundingClientRect.call(el);
            if (clipsX) {
                left = Math.max(left, box.left);
                right = Math.min(right, box.right);
            }
            if (clipsY) {
                top = Math.max(top, box.top);
                bottom = Math.min(bottom, box.bottom);
            }
        }
        return right > left && bottom > top ? [left, top, right, bottom] : null;
    };"""
)

# How far the page can draw pixels of an element away from where it lays the element out: the copies of its text that
# text shadows paint (the element's, its pseudo-elements' and, in an editor that does not clip them, its children's),
# the copies and spread of `filter: drop-shadow()` and `blur()` and the mirror image of `-webkit-box-reflect`, of the
# element and of every element it is drawn in (its flat-tree ancestors), each stretched by the transforms above it.
# Lengths come from computed styles, in px. A reach it cannot bound (an SVG `url()` filter, a 3D transform, content
# drawn in SVG user space) is Infinity: the mask then covers the whole screenshot. An element filtering what lies
# behind it (`backdrop-filter`) can draw a field's pixels under it elsewhere in its own box, so a mask it overlaps grows
# by its spread, or to its box when it cannot bound it. A pseudo-element can filter its backdrop too (`::before`,
# `::after`, the `::backdrop` of a top-layer element, a form control's or a scroller's parts): its box cannot be read,
# so every mask grows by its spread, or covers the whole screenshot when it cannot bound it. `::details-content` draws
# a `<details>` element's content, so its filters, reflection and transform apply to the fields in it. What the page
# cannot let it read (a column's scroll markers) or draws from snapshots of the page (an active view transition) covers
# the whole screenshot. Over-estimates are fine: they only mask more.
_PAINT_REACH_JS = r"""
    // An element's children in its light DOM, then in its open shadow root.
    const elementChildrenOf = (node) => {
        const children = [];
        for (let c = firstElementChildOf(node); c; c = nextElementSiblingOf(c)) children.push(c);
        const shadow = shadowRootOf(node);
        if (shadow) for (let c = fragmentFirstElementChildOf(shadow); c; c = nextElementSiblingOf(c)) children.push(c);
        return children;
    };
    // Every element of the document, open shadow roots included.
    const allElements = () => {
        const out = [];
        const root = documentElementOf(document);
        const stack = root ? [root] : [];
        while (stack.length > 0) {
            const el = stack.pop();
            out.push(el);
            const children = elementChildrenOf(el);
            for (let i = children.length - 1; i >= 0; i--) stack.push(children[i]);
        }
        return out;
    };
    const assignedSlotOf = nativeGetter(Element.prototype, 'assignedSlot');
    const shadowHostOf = nativeGetter(ShadowRoot.prototype, 'host');
    const flatParentOf = (el) => {
        const slot = assignedSlotOf(el);
        if (slot) return slot;
        const parent = parentElementOf(el);
        if (parent) return parent;
        const root = Node.prototype.getRootNode.call(el);
        return root instanceof ShadowRoot ? shadowHostOf(root) : null;
    };
    const PIXEL_KEEPING_FILTERS = /^(?:brightness|contrast|grayscale|hue-rotate|invert|opacity|saturate|sepia)$/i;
    const filterReach = (value) => {
        if (!value || value === 'none') return 0;
        let reach = 0;
        const rest = String(value).replace(/([a-z-]+)\(((?:[^()]|\([^()]*\))*)\)/gi, (_all, name, args) => {
            const fn = name.toLowerCase();
            if (PIXEL_KEEPING_FILTERS.test(fn)) return '';
            const lengths = pxLengths(args);
            if (fn === 'blur') reach += 3 * (lengths[0] || 0);
            else if (fn === 'drop-shadow') reach += (lengths[0] || 0) + (lengths[1] || 0) + 3 * (lengths[2] || 0);
            else reach = Infinity;
            return '';
        });
        return rest.trim() ? Infinity : reach;
    };
    // A reflection mirrors everything the element draws, content overflowing its box included, by an offset that can
    // be a percentage of its box: its reach is not bounded by the element's box.
    const reflectReach = (_el, style) => {
        const reflect = style.webkitBoxReflect;
        return !reflect || reflect === 'none' ? 0 : Infinity;
    };
    const paintReach = (el, style) => filterReach(style.filter) + reflectReach(el, style);
    const TEXT_PSEUDOS = ['::first-line', '::first-letter', '::selection', '::target-text', '::spelling-error', '::grammar-error'];
    // A page registers its own custom highlights: past `MAX_HIGHLIGHTS` of them, text is not read once per highlight
    // but taken to reach anywhere.
    const MAX_HIGHLIGHTS = 16;
    let tooManyHighlights = false;
    try {
        if (typeof CSS !== 'undefined' && CSS.highlights) {
            if (CSS.highlights.size > MAX_HIGHLIGHTS) tooManyHighlights = true;
            else for (const name of CSS.highlights.keys()) TEXT_PSEUDOS.push(`::highlight(${CSS.escape(name)})`);
        }
    } catch (_e) {
        tooManyHighlights = true;
    }
    // A text stroke is centered on the glyph outline, and a miter join reaches half its width times the miter limit
    // past it (4 by default, never less), plus a pixel of antialiasing.
    const strokeReach = (style) => {
        const width = pxSum(style.webkitTextStrokeWidth);
        if (!(width > 0)) return 0;
        const limit = parseFloat(style.strokeMiterlimit);
        return (width / 2) * Math.max(4, limit > 0 ? limit : 4) + 1;
    };
    const textReach = (el, style) => {
        if (tooManyHighlights) return Infinity;
        // a blurred shadow's rasterized tail reaches past its blur radius: every length is counted twice
        let reach = 2 * pxSum(style.textShadow) + strokeReach(style);
        for (const pseudo of TEXT_PSEUDOS) {
            let s;
            try {
                s = getComputedStyle(el, pseudo);
            } catch (_e) {
                return Infinity;
            }
            reach = Math.max(reach, 2 * pxSum(s.textShadow) + strokeReach(s));
        }
        return reach;
    };
    // The largest stretch of a length drawn in the element's own coordinates: the largest singular value of its 2D
    // transform. A 3D transform, which a perspective stretches without bound, and SVG content, scaled by `viewBox`, are
    // Infinity.
    const singularValue = (a, b, c, d) => {
        const s = a * a + b * b + c * c + d * d;
        const det = a * d - b * c;
        return Math.sqrt((s + Math.sqrt(Math.max(0, s * s - 4 * det * det))) / 2);
    };
    const numbersIn = (value) => value.split(/[\s,]+/).filter(Boolean).map(Number);
    const transformScale = (el, style) => {
        if (el instanceof SVGElement) return Infinity;
        let k = 1;
        const t = style.transform;
        if (t && t !== 'none') {
            let m = /^matrix\((.*)\)$/.exec(t);
            if (m) {
                const v = numbersIn(m[1]);
                if (v.length !== 6) return Infinity;
                k *= singularValue(v[0], v[1], v[2], v[3]);
            } else if ((m = /^matrix3d\((.*)\)$/.exec(t))) {
                const v = numbersIn(m[1]);
                const flat = v.length === 16 && [2, 3, 6, 7, 8, 9, 11, 14].every((i) => v[i] === 0) && v[10] === 1 && v[15] === 1;
                if (!flat) return Infinity;
                k *= singularValue(v[0], v[1], v[4], v[5]);
            } else {
                return Infinity;
            }
        }
        const scale = style.scale;
        if (scale && scale !== 'none') {
            const v = numbersIn(scale);
            if (v.length > 2 && v[2] !== 1) return Infinity;
            k *= Math.max(Math.abs(v[0]), Math.abs(v.length > 1 ? v[1] : v[0]));
        }
        const rotate = style.rotate;
        if (rotate && rotate !== 'none' && /\s/.test(rotate.trim())) return Infinity;
        const zoom = parseFloat(style.zoom);
        if (zoom > 1) k *= zoom;
        return k < Infinity ? k : Infinity;
    };
    const stretch = (reach, k) => (reach > 0 ? reach * k : 0);
    // What an element adds to the pixels of what it draws, as `[scale, reach]`: `scale` stretches its children's
    // coordinates to its parent's, and `reach` is in its parent's px. A `<details>` element draws its content in its
    // `::details-content` (its `<summary>` too, which only masks more): that pseudo-element's filters and reflection
    // copy, and its transform stretches, what the element's children draw. It never shrinks them.
    const contentEffects = (el, style) => {
        const scale = transformScale(el, style);
        const reach = stretch(paintReach(el, style), scale);
        if (!(el instanceof HTMLDetailsElement)) return [scale, reach];
        const dc = getComputedStyle(el, '::details-content');
        const inner = scale * Math.max(1, transformScale(null, dc));
        return [inner, reach + stretch(paintReach(null, dc), inner)];
    };
    // How far, in viewport px, the pixels of `el` can be drawn from its layout box, `inner` being a reach in its own px.
    // Each element it is drawn in (itself included) adds its own reach and stretches everything below it by its
    // transform. Per element, `scale` is the stretch from its coordinates to the viewport and `reach` what it and the
    // elements above it add, kept for the read so each element's style is read once, however many fields it holds.
    const chains = new Map();
    const chainOf = (el) => {
        const path = [];
        let node = el;
        while (node && !chains.has(node)) {
            path.push(node);
            node = flatParentOf(node);
        }
        let above = node ? chains.get(node) : { scale: 1, reach: 0 };
        for (let i = path.length - 1; i >= 0; i--) {
            const [scale, reach] = contentEffects(path[i], getComputedStyle(path[i]));
            above = { scale: scale * above.scale, reach: stretch(reach, above.scale) + above.reach };
            chains.set(path[i], above);
        }
        return above;
    };
    const reachInViewport = (el, inner) => {
        const chain = chainOf(el);
        const reach = stretch(inner, chain.scale) + chain.reach;
        return reach < Infinity ? reach : Infinity;
    };
    // In an editor, the reach of its text and of its children, in its own px: nothing when it clips what it draws.
    // One budget of children read covers every editor of the read, so many editors cost no more than one large one;
    // past it, the reach is unbounded.
    const MAX_EDITOR_NODES = 5000;
    let editorNodesRead = 0;
    const contentReach = (el, style) => {
        const [clipsX, clipsY] = ownClip(el, style);
        if (clipsX && clipsY) return 0;
        let reach = textReach(el, style);
        const stack = [[el, 1]];
        while (stack.length > 0) {
            const [node, k] = stack.pop();
            // an open shadow root's elements draw the slotted text, so their filters apply to it
            for (const c of elementChildrenOf(node)) {
                if (++editorNodesRead > MAX_EDITOR_NODES) return Infinity;
                const s = getComputedStyle(c);
                const [scale, effects] = contentEffects(c, s);
                const kc = k * scale;
                reach += stretch(textReach(c, s), kc) + stretch(effects, k);
                if (!(reach < Infinity)) return Infinity;
                stack.push([c, kc]);
            }
        }
        return reach;
    };
    // A form field clips its own text and its text shadows to its box.
    const maskReach = (el) => {
        const field = el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement;
        return reachInViewport(el, field ? 0 : contentReach(el, getComputedStyle(el)));
    };
    const EVERYWHERE = [-1e7, -1e7, 3e7, 3e7];
    const grow = (box, reach) => {
        if (!(reach < Infinity)) return EVERYWHERE.slice();
        if (reach <= 0) return box;
        return [box[0] - reach, box[1] - reach, box[2] + 2 * reach, box[3] + 2 * reach];
    };
    const overlaps = (a, b) => a[0] < b[0] + b[2] && b[0] < a[0] + a[2] && a[1] < b[1] + b[3] && b[1] < a[1] + a[3];
    const union = (a, b) => {
        const left = Math.min(a[0], b[0]);
        const top = Math.min(a[1], b[1]);
        return [left, top, Math.max(a[0] + a[2], b[0] + b[2]) - left, Math.max(a[1] + a[3], b[1] + b[3]) - top];
    };
    const backdropOf = (style) => {
        const value = style.backdropFilter || style.webkitBackdropFilter;
        return value && value !== 'none' ? value : null;
    };
    // The pseudo-elements of an element that can filter their backdrop: `::before` and `::after` of every element,
    // the others only where they can be drawn (a top-layer element's `::backdrop`, form controls' parts, a scroller's
    // buttons and marker group, and every element's scroll marker once the page has a marker group).
    const SCROLL_BUTTONS = ['up', 'down', 'left', 'right', 'block-start', 'block-end', 'inline-start', 'inline-end'];
    // Only a dialog, a popover or, while the document shows one, a fullscreen element can be in the top layer.
    const TOP_LAYER = [':modal', ':popover-open', ':fullscreen'];
    const hasAttribute = (el, name) => Element.prototype.hasAttribute.call(el, name);
    const inTopLayer = (el, fullscreen) => {
        if (!fullscreen && !(el instanceof HTMLDialogElement) && !hasAttribute(el, 'popover')) return false;
        for (const selector of TOP_LAYER) {
            try {
                if (matches(el, selector)) return true;
            } catch (_e) {}
        }
        return false;
    };
    const scrolls = (overflow) => overflow !== 'visible' && overflow !== 'clip';
    const backdropPseudosOf = (el, style, markers, fullscreen) => {
        const out = ['::before', '::after'];
        if (markers) out.push('::scroll-marker');
        if (inTopLayer(el, fullscreen)) out.push('::backdrop');
        if (el instanceof HTMLSelectElement) out.push('::picker-icon');
        else if (el instanceof HTMLOptionElement) out.push('::checkmark');
        else if (el instanceof HTMLInputElement) out.push('::file-selector-button');
        else if (el instanceof HTMLDetailsElement) out.push('::details-content');
        if (scrolls(style.overflowX) || scrolls(style.overflowY)) {
            for (const direction of SCROLL_BUTTONS) out.push(`::scroll-button(${direction})`);
            if (style.scrollMarkerGroup && style.scrollMarkerGroup !== 'none') out.push('::scroll-marker-group');
        }
        return out;
    };
    // The backdrops of a read, real elements and pseudo-elements alike, or null past `MAX_BACKDROPS`: every mask then
    // covers the whole screenshot, so a page cannot make the read slow with many of them. It is null too when the page
    // draws what the read cannot measure: an active view transition draws snapshots of the page wherever its
    // pseudo-elements put them, and a column's scroll markers (`::column::scroll-marker`) have no style to read.
    const MAX_BACKDROPS = 64;
    const backdropsIn = (elements) => {
        let transition;
        try {
            transition = matches(documentElementOf(document), ':active-view-transition');
        } catch (_e) {
            transition = typeof document.startViewTransition === 'function';
        }
        if (transition) return null;
        const styles = elements.map((el) => getComputedStyle(el));
        let markers = false;
        for (const style of styles) {
            if (!style.scrollMarkerGroup || style.scrollMarkerGroup === 'none') continue;
            markers = true;
            if (style.columnCount !== 'auto' || style.columnWidth !== 'auto') return null;
        }
        const fullscreen = Boolean(document.fullscreenElement);
        const out = [];
        for (let i = 0; i < elements.length; i++) {
            const el = elements[i];
            const value = backdropOf(styles[i]);
            if (value) {
                if (out.length >= MAX_BACKDROPS) return null;
                const r = rectOf(el);
                const box = grow([r.left, r.top, r.width, r.height], reachInViewport(el, 0));
                out.push({ el, box, reach: reachInViewport(el, filterReach(value)) });
            }
            for (const pseudo of backdropPseudosOf(el, styles[i], markers, fullscreen)) {
                let s;
                try {
                    s = getComputedStyle(el, pseudo);
                } catch (_e) {
                    return null;
                }
                const v = backdropOf(s);
                if (!v) continue;
                if (out.length >= MAX_BACKDROPS) return null;
                // its box cannot be read: it is taken to overlap every mask, and to lie in front of every field (a
                // pseudo-element of a field's ancestor is drawn among the field and its siblings, `::backdrop` above
                // the whole document)
                const inner = stretch(filterReach(v) + paintReach(null, s), transformScale(null, s));
                out.push({ el: null, box: EVERYWHERE.slice(), reach: reachInViewport(el, inner) });
            }
        }
        return out;
    };
    // An element's box grown to every pixel of it the page draws. Each backdrop in front of it (not the element or its
    // ancestors, whose backdrop lies behind it) can filter its pixels once, in paint order, and the backdrops drawn
    // after it filter that copy again: an unbounded one moves pixels anywhere in its box, a bounded one by its spread.
    // Whatever the order, a pixel then lies within the element's box joined with the boxes of the unbounded backdrops
    // it reaches, grown by the spread of every bounded backdrop it reaches. The backdrops it reaches are gathered until
    // that box reaches no other: at most `MAX_BACKDROPS` passes over at most `MAX_BACKDROPS` of them.
    // Which backdrops an element is drawn in (itself included), as a bit mask over a read's backdrops, kept per element
    // like `chainOf` so each element is visited once.
    const backdropBits = new Map();
    let backdropBitsRead = false;
    const behindMasks = new Map();
    const behindMaskOf = (el, backdrops) => {
        if (!backdropBitsRead) {
            backdropBitsRead = true;
            backdrops.forEach((b, i) => b.el && backdropBits.set(b.el, 1n << BigInt(i)));
        }
        const path = [];
        let node = el;
        while (node && !behindMasks.has(node)) {
            path.push(node);
            node = flatParentOf(node);
        }
        let mask = node ? behindMasks.get(node) : 0n;
        for (let i = path.length - 1; i >= 0; i--) {
            mask |= backdropBits.get(path[i]) || 0n;
            behindMasks.set(path[i], mask);
        }
        return mask;
    };
    const paintedBox = (el, box, reach, backdrops) => {
        box = grow(box, reach);
        if (backdrops === null) return EVERYWHERE.slice();
        if (backdrops.length === 0) return box;
        const behind = behindMaskOf(el, backdrops);
        const pending = backdrops.filter((_b, i) => !(behind & (1n << BigInt(i))));
        let joined = box;
        let spread = 0;
        const reached = pending.map(() => false);
        let grew = true;
        while (grew) {
            grew = false;
            for (let i = 0; i < pending.length; i++) {
                const b = pending[i];
                if (reached[i] || !overlaps(b.box, box)) continue;
                reached[i] = true;
                grew = true;
                if (b.reach < Infinity) spread += b.reach;
                else joined = union(joined, b.box);
            }
            box = grow(joined, spread);
        }
        return box;
    };"""

# DOM reads the page cannot redirect: a `<form>` exposes its controls as properties named after their `name` or `id`,
# and they win over its own properties and methods, also in an isolated world (`<input name="firstElementChild">` makes
# `form.firstElementChild` that input). Every read below goes through the prototype that defines it, as
# `js/buildDomNode.js` does.
_NATIVE_DOM_JS = (
    _VISIBLE_TEXT_EXTENT_JS
    + """
    const nativeGetter = (proto, name) => {
        const get = Object.getOwnPropertyDescriptor(proto, name).get;
        return (node) => get.call(node);
    };
    const firstElementChildOf = nativeGetter(Element.prototype, 'firstElementChild');
    const nextElementSiblingOf = nativeGetter(Element.prototype, 'nextElementSibling');
    const fragmentFirstElementChildOf = nativeGetter(DocumentFragment.prototype, 'firstElementChild');
    const shadowRootOf = nativeGetter(Element.prototype, 'shadowRoot');
    const parentElementOf = nativeGetter(Node.prototype, 'parentElement');
    const documentElementOf = nativeGetter(Document.prototype, 'documentElement');
    const textContentOf = nativeGetter(Node.prototype, 'textContent');
    const inputValueOf = nativeGetter(HTMLInputElement.prototype, 'value');
    const textareaValueOf = nativeGetter(HTMLTextAreaElement.prototype, 'value');
    const matches = (el, selector) => Element.prototype.matches.call(el, selector);
    const rectOf = (el) => Element.prototype.getBoundingClientRect.call(el);
    // The text an element shows: a form field's value, or the text content of an editable element.
    const elementText = (el) => {
        if (el instanceof HTMLInputElement) return inputValueOf(el);
        if (el instanceof HTMLTextAreaElement) return textareaValueOf(el);
        return textContentOf(el) || '';
    };
    // Where an element shows its text. A form field clips its text to its box; the text of an editable element can
    // overflow it (`overflow: visible`), so its box is grown to the extent of the text it renders.
    const textBox = (el) => {
        const r = rectOf(el);
        let left = r.left, top = r.top, right = r.right, bottom = r.bottom;
        if (!(el instanceof HTMLInputElement) && !(el instanceof HTMLTextAreaElement)) {
            const t = visibleTextExtent(el);
            if (t) {
                left = Math.min(left, t[0]);
                top = Math.min(top, t[1]);
                right = Math.max(right, t[2]);
                bottom = Math.max(bottom, t[3]);
            }
        }
        return [left, top, right - left, bottom - top];
    };"""
    + _PAINT_REACH_JS
)

# Playwright returns the matches of a selector list (`_MASKABLE_SELECTOR`) in DOM order, a shadow host's light-DOM
# children before its open shadow root's (its `sortInDOMOrder`). Walk the same order so `locator(...).nth(i)` is the
# i-th reading. Each reading's box covers every pixel the page draws of it (`paintedBox`), and each frame element is
# listed as its box, then the box its pixels can be drawn in.
_SNAP_FRAME_HELPER_JS = f"""const snapFrame = () => {{
    if (!document) return {{ inputs: [], frames: [], viewport: null, roots: [], key: '' }};
    {_NATIVE_DOM_JS}
    const inputs = [];
    const frames = [];
    const painted = [];
    const elements = [];
    const roots = [document];
    const root = documentElementOf(document);
    const stack = root ? [root] : [];
    while (stack.length > 0) {{
        const el = stack.pop();
        elements.push(el);
        if (matches(el, '{_MASKABLE_SELECTOR}')) {{
            // only under a parent that lays out a box: a `display: contents` editor has none to mask
            const editorChild =
                !(el instanceof HTMLInputElement) &&
                !(el instanceof HTMLTextAreaElement) &&
                matches(el, '{_EDITOR_CHILD_SELECTOR}') &&
                Element.prototype.getClientRects.call(parentElementOf(el)).length > 0;
            const entry = [elementText(el), ...(editorChild ? [0, 0, 0, 0] : textBox(el))];
            inputs.push(entry);
            if (entry[3] > 0 && entry[4] > 0) painted.push([el, entry, 1, maskReach]);
        }}
        if (matches(el, 'iframe, frame')) {{
            const r = rectOf(el);
            const entry = [r.left, r.top, r.width, r.height, r.left, r.top, r.width, r.height];
            frames.push(entry);
            if (r.width > 0 && r.height > 0) painted.push([el, entry, 4, (f) => reachInViewport(f, 0)]);
        }}
        const children = [];
        for (let c = firstElementChildOf(el); c; c = nextElementSiblingOf(c)) children.push(c);
        const shadow = shadowRootOf(el);
        if (shadow) {{
            roots.push(shadow);
            for (let c = fragmentFirstElementChildOf(shadow); c; c = nextElementSiblingOf(c)) children.push(c);
        }}
        for (let i = children.length - 1; i >= 0; i--) stack.push(children[i]);
    }}
    const backdrops = painted.length > 0 ? backdropsIn(elements) : [];
    for (const [el, entry, at, reachOf] of painted) {{
        const box = paintedBox(el, entry.slice(at, at + 4), reachOf(el), backdrops);
        entry.splice(at, 4, ...box);
    }}
    const vv = window.visualViewport;
    const viewport = [
        window.innerWidth,
        window.innerHeight,
        vv ? vv.offsetLeft : 0,
        vv ? vv.offsetTop : 0,
        vv ? vv.scale : 1,
    ];
    return {{ inputs, frames, viewport, roots, key: JSON.stringify([inputs, frames, viewport]) }};
}};"""

_ISOLATED_READ_FRAME_JS = f"""(() => {{
    {_SNAP_FRAME_HELPER_JS}
    const s = snapFrame();
    return {{ inputs: s.inputs, viewport: s.viewport }};
}})()"""

_ISOLATED_FRAME_MASKS_JS = f"""(() => {{
    {_SNAP_FRAME_HELPER_JS}
    return snapFrame().frames;
}})()"""


def _start_watch_js(token: str) -> str:
    token_lit = json.dumps(token)
    return f"""(() => {{
    {_SNAP_FRAME_HELPER_JS}
    const initial = snapFrame();
    const state = {{ changed: false, stopped: false, key: initial.key, rafId: 0, observers: [], cleanups: [] }};
    const check = () => {{
        if (state.stopped) return;
        const cur = snapFrame();
        if (cur.key !== state.key) state.changed = true;
    }};
    const trackedSelector = '{_MASKABLE_SELECTOR}, iframe, frame';
    const hasTrackedNode = (node) => {{
        if (!(node instanceof Element)) return false;
        // through `Element.prototype`: a form's named controls shadow its own methods
        if (Element.prototype.matches.call(node, trackedSelector)) return true;
        return Element.prototype.querySelector.call(node, trackedSelector) !== null;
    }};
    if (typeof MutationObserver === 'function') {{
        const mo = new MutationObserver((records) => {{
            for (const rec of records) {{
                if (rec.type === 'childList') {{
                    for (const n of rec.addedNodes) {{ if (hasTrackedNode(n)) state.changed = true; }}
                    for (const n of rec.removedNodes) {{ if (hasTrackedNode(n)) state.changed = true; }}
                }}
            }}
            check();
        }});
        for (const r of initial.roots) {{
            const target = r === document ? document.documentElement : r;
            if (target) mo.observe(target, {{ attributes: true, characterData: true, childList: true, subtree: true }});
        }}
        state.observers.push(mo);
    }}
    if (typeof ResizeObserver === 'function') {{
        const ro = new ResizeObserver(() => check());
        for (const r of initial.roots) {{
            for (const el of r.querySelectorAll('{_MASKABLE_SELECTOR}, iframe, frame')) ro.observe(el);
        }}
        if (document.documentElement) ro.observe(document.documentElement);
        state.observers.push(ro);
    }}
    const addListener = (target, type, opts) => {{
        if (!target || typeof target.addEventListener !== 'function') return;
        target.addEventListener(type, check, opts);
        state.cleanups.push(() => target.removeEventListener(type, check, opts));
    }};
    if (document) {{
        for (const ev of ['scroll', 'transitionrun', 'transitionstart', 'animationstart']) {{
            addListener(document, ev, {{ capture: true, passive: true }});
        }}
    }}
    if (window.visualViewport) {{
        addListener(window.visualViewport, 'scroll', {{ passive: true }});
        addListener(window.visualViewport, 'resize', {{ passive: true }});
    }}
    if (typeof requestAnimationFrame === 'function') {{
        const tick = () => {{
            if (state.stopped) return;
            check();
            state.rafId = requestAnimationFrame(tick);
        }};
        state.rafId = requestAnimationFrame(tick);
    }}
    const watches = globalThis.__notteMaskWatches || (globalThis.__notteMaskWatches = Object.create(null));
    watches[{token_lit}] = state;
    return {{ inputs: initial.inputs, viewport: initial.viewport }};
}})()"""


def _stop_watch_js(token: str) -> str:
    token_lit = json.dumps(token)
    return f"""(() => {{
    {_SNAP_FRAME_HELPER_JS}
    const watches = globalThis.__notteMaskWatches;
    const state = watches ? watches[{token_lit}] : null;
    if (watches) delete watches[{token_lit}];
    let changed = true;
    if (state) {{
        state.stopped = true;
        if (state.rafId && typeof cancelAnimationFrame === 'function') cancelAnimationFrame(state.rafId);
        for (const obs of state.observers) {{
            try {{ obs.disconnect(); }} catch (_e) {{}}
        }}
        for (const fn of state.cleanups || []) {{
            try {{ fn(); }} catch (_e) {{}}
        }}
        const finalSnap = snapFrame();
        changed = Boolean(state.changed || finalSnap.key !== state.key);
        return {{ inputs: finalSnap.inputs, viewport: finalSnap.viewport, changed }};
    }}
    const fallback = snapFrame();
    return {{ inputs: fallback.inputs, viewport: fallback.viewport, changed: true }};
}})()"""


def _canonical_box(x: float, y: float, width: float, height: float) -> _MaskBox:
    return (round(x, 2), round(y, 2), round(width, 2), round(height, 2))


def _finite_number(value: _JsonValue) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Error("Malformed numeric coordinate while scanning for screenshot masking")
    num = float(value)
    if not math.isfinite(num):
        raise Error("Non-finite coordinate while scanning for screenshot masking")
    return num


def _parse_input_readings(raw: _JsonValue) -> list[_InputReading]:
    if not isinstance(raw, list):
        raise Error("Unexpected non-list result while reading inputs for screenshot masking")
    readings: list[_InputReading] = []
    for item in raw:
        if not isinstance(item, list):
            raise Error("Malformed input reading while scanning for screenshot masking")
        if len(item) != 5 or not isinstance(item[0], str):
            raise Error("Malformed input reading shape while scanning for screenshot masking")
        val = item[0]
        x = _finite_number(item[1])
        y = _finite_number(item[2])
        width = _finite_number(item[3])
        height = _finite_number(item[4])
        if width < 0 or height < 0:
            raise Error("Negative input dimensions while scanning for screenshot masking")
        box: _MaskBox | None = _canonical_box(x, y, width, height) if width > 0 and height > 0 else None
        readings.append((val, box))
    return readings


def _parse_viewport_metrics(raw: _JsonValue) -> _ViewportMetrics:
    if not isinstance(raw, list):
        raise Error("Malformed viewport metrics while scanning for screenshot masking")
    if len(raw) != 5:
        raise Error("Malformed viewport metrics shape while scanning for screenshot masking")
    width = _finite_number(raw[0])
    height = _finite_number(raw[1])
    offset_x = _finite_number(raw[2])
    offset_y = _finite_number(raw[3])
    scale = _finite_number(raw[4])
    if width <= 0 or height <= 0 or scale <= 0:
        raise Error("Invalid viewport dimensions while scanning for screenshot masking")
    return (round(width, 2), round(height, 2), round(offset_x, 2), round(offset_y, 2), round(scale, 4))


def _parse_frame_payload(
    raw_val: _JsonValue, *, top_frame: bool
) -> tuple[list[_InputReading], _ViewportMetrics | None, bool]:
    """Readings, viewport and watch state of one frame. Only the top frame's viewport is read: the pixel masks use
    it alone, and a hidden child iframe (`display:none`, 0x0) reports a 0x0 viewport that must not fail the capture.
    """
    if not isinstance(raw_val, dict):
        raise Error("Malformed isolated-world payload during screenshot masking")
    readings = _parse_input_readings(raw_val.get("inputs"))
    raw_vp = raw_val.get("viewport")
    viewport = _parse_viewport_metrics(raw_vp) if top_frame and raw_vp is not None else None
    raw_changed = raw_val.get("changed", False)
    if not isinstance(raw_changed, bool):
        raise Error("Malformed watch state during screenshot masking")
    return readings, viewport, raw_changed


def _is_isolated_reader(frame: Frame) -> bool:
    """Whether fields are read from an isolated world (`snapFrame`): stock Playwright Chromium and Patchright."""
    return _is_playwright_chromium(frame) or type(frame).__module__.startswith("patchright.")


def _is_utility_reader(frame: Frame) -> bool:
    """Non-Chromium stock Playwright (Firefox): fields are read from Playwright's utility world, which can read
    values and boxes but not measure where the page draws them."""
    return type(frame).__module__.startswith("playwright.") and not _is_playwright_chromium(frame)


def _is_playwright_chromium(frame: Frame) -> bool:
    if not type(frame).__module__.startswith("playwright."):
        return False
    browser = frame.page.context.browser
    return browser is None or browser.browser_type.name == "chromium"


async def _cdp_eval_isolated(cdp: CDPSession, ctx_id: int, expression: str) -> _JsonValue:
    eval_resp = await _cdp_send(
        cdp,
        "Runtime.evaluate",
        {"contextId": ctx_id, "expression": expression, "returnByValue": True},
    )
    if "exceptionDetails" in eval_resp:
        raise Error("CDP isolated-world evaluation failed during screenshot masking")
    result = eval_resp.get("result")
    if not isinstance(result, dict) or "value" not in result:
        raise Error("Missing by-value CDP result during screenshot masking")
    return cast(_CdpRemoteResult, result).get("value")


async def _open_cdp_isolated_contexts(frame: Frame) -> tuple[CDPSession, list[int]]:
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
                raise

    try:
        tree_resp = await _cdp_send(cdp, "Page.getFrameTree")
        root = tree_resp.get("frameTree")
        if not isinstance(root, dict):
            raise Error("Failed to read CDP frame tree for screenshot masking")
        root_node = cast(_CdpFrameTreeNode, root)
        if own_session:
            root_frame = root_node.get("frame")
            fid = root_frame.get("id") if root_frame is not None else None
            frame_ids = [fid] if isinstance(fid, str) else []
        else:
            frame_ids = _matching_cdp_frame_ids(root_node, frame.url, frame.name)
        if not frame_ids:
            raise Error("Failed to resolve CDP frame ID for screenshot masking")

        ctx_ids: list[int] = []
        for fid in frame_ids:
            world = await _cdp_send(cdp, "Page.createIsolatedWorld", {"frameId": fid, "worldName": "notte-mask-read"})
            ctx_id = world.get("executionContextId")
            if not isinstance(ctx_id, int):
                raise Error("Failed to create CDP isolated world for screenshot masking")
            ctx_ids.append(ctx_id)
        return cdp, ctx_ids
    except BaseException:
        try:
            await cdp.detach()
        except _DRIVER_ERRORS:
            pass
        raise


async def _cdp_read_frame_inputs(frame: Frame) -> tuple[list[_InputReading], _ViewportMetrics | None, bool]:
    """Passively read `(value, rect)` and viewport metrics for `frame` inside a CDP isolated world.

    Runs outside main-world JS, dispatches zero DOM or target-marker events, and fails closed on CDP errors.
    """
    cdp, ctx_ids = await _open_cdp_isolated_contexts(frame)
    try:
        readings: list[_InputReading] = []
        viewport: _ViewportMetrics | None = None
        for ctx_id in ctx_ids:
            raw_val = await _cdp_eval_isolated(cdp, ctx_id, _ISOLATED_READ_FRAME_JS)
            ctx_readings, ctx_vp, _ = _parse_frame_payload(raw_val, top_frame=frame.parent_frame is None)
            readings.extend(ctx_readings)
            if len(ctx_ids) == 1:
                viewport = ctx_vp
        return readings, viewport, len(ctx_ids) > 1
    finally:
        try:
            await cdp.detach()
        except _DRIVER_ERRORS:
            pass


# Covers every screenshot, in page coordinates: Firefox has no isolated world to measure where the page draws a field's
# pixels in, so a secret shown there masks the whole screenshot.
_WHOLE_SCREENSHOT: _MaskBox = (-1e7, -1e7, 3e7, 3e7)


async def _playwright_utility_read_frame_inputs(frame: Frame) -> list[_InputReading]:
    """Trusted utility-world read for non-Chromium stock Playwright (e.g. Firefox without CDP).

    Uses Playwright's isolated utility world (`element_handles` + `input_value`) and driver layout (`bounding_box`)
    so page-controlled main-world JavaScript cannot spoof values or geometry.
    """
    handles: list[ElementHandle] = []
    readings: list[_InputReading] = []
    try:
        handles = await frame.locator(_MASKABLE_SELECTOR).element_handles()
        for handle in handles:
            editable = False
            try:
                val = await handle.input_value()
            except _DRIVER_ERRORS:
                # not a form field: an editable element, whose text the utility world reads
                val = await handle.text_content() or ""
                editable = True
            raw_box = await handle.bounding_box()
            box: _MaskBox | None = None
            if raw_box is not None:
                x = _finite_number(raw_box["x"])
                y = _finite_number(raw_box["y"])
                width = _finite_number(raw_box["width"])
                height = _finite_number(raw_box["height"])
                if width < 0 or height < 0:
                    raise Error("Negative input dimensions while scanning for screenshot masking")
                # an editable element shows text past an empty box; a form field clips its own
                if editable or (width > 0 and height > 0):
                    box = _canonical_box(x, y, width, height)
            readings.append((val, box))
        return readings
    finally:
        for handle in handles:
            try:
                await handle.dispose()
            except _DRIVER_ERRORS:
                pass


async def _read_frame_inputs(frame: Frame) -> tuple[list[_InputReading], _ViewportMetrics | None, bool]:
    """Passively read `(value, rect)` and viewport metrics for `frame` without sending secrets into JS."""
    if _is_playwright_chromium(frame):
        return await _cdp_read_frame_inputs(frame)
    if type(frame).__module__.startswith("playwright."):
        # Non-Chromium stock Playwright (e.g. Firefox): no CDP available; use trusted utility-world handles, not main-world evaluate_all.
        return await _playwright_utility_read_frame_inputs(frame), None, False
    if type(frame).__module__.startswith("patchright."):
        raw_payload: _JsonValue = await frame.evaluate(f"() => {_ISOLATED_READ_FRAME_JS}")
        readings, viewport, _ = _parse_frame_payload(raw_payload, top_frame=frame.parent_frame is None)
        return readings, viewport, False
    # Test doubles without a Playwright/Patchright driver module.
    raw: _JsonValue = await frame.locator(_MASKABLE_SELECTOR).evaluate_all(_EVAL_ALL_READ_INPUTS_JS)
    return _parse_input_readings(raw), None, False


def _parse_frame_masks(raw: _JsonValue) -> list[tuple[_MaskBox, _MaskBox]]:
    if not isinstance(raw, list):
        raise Error("Malformed frame boxes while scanning for screenshot masking")
    masks: list[tuple[_MaskBox, _MaskBox]] = []
    for item in raw:
        if not isinstance(item, list) or len(item) != 8:
            raise Error("Malformed frame box while scanning for screenshot masking")
        v = [_finite_number(n) for n in item]
        masks.append((_canonical_box(*v[:4]), _canonical_box(*v[4:])))
    return masks


async def _read_frame_masks(frame: Frame) -> list[tuple[_MaskBox, _MaskBox]]:
    """`(box, painted box)` of each `<iframe>`/`<frame>` element of `frame`: the page can draw a child frame's pixels
    outside its box (a drop shadow or reflection of an element it sits in), read like the fields (`snapFrame`)."""
    if _is_playwright_chromium(frame):
        cdp, ctx_ids = await _open_cdp_isolated_contexts(frame)
        try:
            masks: list[tuple[_MaskBox, _MaskBox]] = []
            for ctx_id in ctx_ids:
                masks.extend(_parse_frame_masks(await _cdp_eval_isolated(cdp, ctx_id, _ISOLATED_FRAME_MASKS_JS)))
            return masks
        finally:
            try:
                await cdp.detach()
            except _DRIVER_ERRORS:
                pass
    if type(frame).__module__.startswith("patchright."):
        return _parse_frame_masks(cast(_JsonValue, await frame.evaluate(f"() => {_ISOLATED_FRAME_MASKS_JS}")))
    return []


def _union_box(a: _MaskBox, b: _MaskBox) -> _MaskBox:
    left = min(a[0], b[0])
    top = min(a[1], b[1])
    return _canonical_box(left, top, max(a[0] + a[2], b[0] + b[2]) - left, max(a[1] + a[3], b[1] + b[3]) - top)


class _FrameWatchHandle:
    """Active isolated-world layout watcher held across `take_screenshot` to catch transient screenshot-time shifts."""

    def __init__(
        self,
        frame: Frame,
        token: str,
        *,
        cdp: CDPSession | None = None,
        ctx_ids: list[int] | None = None,
    ) -> None:
        self.frame: Frame = frame
        self.token: str = token
        self.cdp: CDPSession | None = cdp
        self.ctx_ids: list[int] = ctx_ids if ctx_ids is not None else []
        self._stopped_ctx_ids: set[int] = set()
        self._patchright_stopped: bool = False
        self._patchright_closing: bool = False

    async def stop_and_read(self) -> tuple[list[_InputReading], _ViewportMetrics | None, bool]:
        """Stop observers/rAF and return `(readings, viewport, changed)`."""
        expr = _stop_watch_js(self.token)
        if self.cdp is not None:
            try:
                readings: list[_InputReading] = []
                viewport: _ViewportMetrics | None = None
                changed = False
                for ctx_id in self.ctx_ids:
                    raw_val = await _cdp_eval_isolated(self.cdp, ctx_id, expr)
                    self._stopped_ctx_ids.add(ctx_id)
                    ctx_readings, ctx_vp, ctx_changed = _parse_frame_payload(
                        raw_val, top_frame=self.frame.parent_frame is None
                    )
                    readings.extend(ctx_readings)
                    if len(self.ctx_ids) == 1:
                        viewport = ctx_vp
                    changed = changed or ctx_changed
                return readings, viewport, changed
            finally:
                await self.close()
        raw_val = cast(_JsonValue, await self.frame.evaluate(f"() => {expr}"))
        self._patchright_stopped = True
        return _parse_frame_payload(raw_val, top_frame=self.frame.parent_frame is None)

    async def close(self, *, timeout_s: float = 1.0) -> None:
        """Bounded best-effort cleanup for any contexts/observers not yet stopped."""
        if self.cdp is not None:
            cdp = self.cdp
            self.cdp = None
            try:
                async with asyncio.timeout(timeout_s):
                    for ctx_id in self.ctx_ids:
                        if ctx_id in self._stopped_ctx_ids:
                            continue
                        try:
                            _ = await _cdp_send(
                                cdp,
                                "Runtime.evaluate",
                                {"contextId": ctx_id, "expression": _stop_watch_js(self.token), "returnByValue": True},
                            )
                            self._stopped_ctx_ids.add(ctx_id)
                        except _DRIVER_ERRORS:
                            pass
            except TimeoutError:
                pass
            finally:
                try:
                    async with asyncio.timeout(min(0.5, timeout_s)):
                        await cdp.detach()
                except TimeoutError:
                    pass
                except _DRIVER_ERRORS:
                    pass
        elif (
            not self._patchright_stopped
            and not self._patchright_closing
            and type(self.frame).__module__.startswith("patchright.")
            and not (self.frame.parent_frame is not None and self.frame.is_detached())
        ):
            self._patchright_closing = True
            try:
                async with asyncio.timeout(timeout_s):
                    _ = await self.frame.evaluate(f"() => {_stop_watch_js(self.token)}")
                    self._patchright_stopped = True
            except TimeoutError:
                pass
            except _DRIVER_ERRORS:
                pass
            finally:
                self._patchright_closing = False


async def _close_watches(watches: Collection[_FrameWatchHandle], *, timeout_s: float) -> None:
    """Close multiple frame watches concurrently within a shared bounded timeout."""
    if not watches:
        return
    _ = await asyncio.gather(*(watch.close(timeout_s=timeout_s) for watch in watches))


async def _start_frame_watch(
    frame: Frame,
) -> tuple[list[_InputReading], _ViewportMetrics | None, _FrameWatchHandle | None]:
    """Start an isolated-world layout watcher with a per-frame unique token and return initial readings + watch handle."""
    token = secrets.token_hex(12)
    expr = _start_watch_js(token)
    if _is_playwright_chromium(frame):
        cdp, ctx_ids = await _open_cdp_isolated_contexts(frame)
        watch = _FrameWatchHandle(frame, token, cdp=cdp, ctx_ids=ctx_ids)
        try:
            readings: list[_InputReading] = []
            viewport: _ViewportMetrics | None = None
            for ctx_id in ctx_ids:
                raw_val = await _cdp_eval_isolated(cdp, ctx_id, expr)
                ctx_readings, ctx_vp, _ = _parse_frame_payload(raw_val, top_frame=frame.parent_frame is None)
                readings.extend(ctx_readings)
                if len(ctx_ids) == 1:
                    viewport = ctx_vp
            return readings, viewport, watch
        except BaseException:
            await watch.close()
            raise
    if type(frame).__module__.startswith("patchright."):
        watch = _FrameWatchHandle(frame, token)
        try:
            raw_val = cast(_JsonValue, await frame.evaluate(f"() => {expr}"))
            readings, viewport, _ = _parse_frame_payload(raw_val, top_frame=frame.parent_frame is None)
            return readings, viewport, watch
        except BaseException:
            await watch.close()
            raise
    readings, viewport, _ = await _read_frame_inputs(frame)
    return readings, viewport, None


def _top_level_child_frame(frame: Frame) -> Frame:
    """Walk up from a nested child frame to the direct child frame of the main frame."""
    cur = frame
    while cur.parent_frame is not None and cur.parent_frame.parent_frame is not None:
        cur = cur.parent_frame
    return cur


def _secret_holding_indices(secrets: SecretMatcher, inputs: list[_InputReading]) -> set[int]:
    """The indices of a frame's `inputs` (in document order) that show a secret, or a part of a secret spread over
    fields side by side: a code typed one digit per box, a card number in four boxes of four digits. No field holds
    such a secret alone, but the parts read together give it back (`SecretMatcher.split_spans`). Only the inputs
    that show their text (with a box) are read together: a hidden input has nothing to mask."""
    holding = {i for i, (val, _) in enumerate(inputs) if secrets.contains_secret(val)}
    shown = [i for i, (_, box) in enumerate(inputs) if box is not None]
    return holding | {shown[i] for i in secrets.split_indices([inputs[i][0] for i in shown])}


def _apply_pixel_masks(
    raw_bytes: bytes,
    boxes: list[_MaskBox],
    viewport_width: float,
    viewport_height: float,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    visual_scale: float = 1.0,
) -> bytes:
    from PIL import Image, ImageDraw

    with Image.open(BytesIO(raw_bytes)) as src:
        img_format = src.format or "JPEG"
        img = src.convert("RGBA") if img_format == "PNG" and "A" in src.getbands() else src.convert("RGB")
    scale_x = (img.width / viewport_width) * visual_scale
    scale_y = (img.height / viewport_height) * visual_scale
    draw = ImageDraw.Draw(img)
    fill: tuple[int, int, int] | tuple[int, int, int, int] = (*_MASK_COLOR, 255) if img.mode == "RGBA" else _MASK_COLOR
    for x, y, width, height in boxes:
        x0 = max(0, math.floor((x - offset_x) * scale_x))
        y0 = max(0, math.floor((y - offset_y) * scale_y))
        x1 = min(img.width, math.ceil((x - offset_x + width) * scale_x))
        y1 = min(img.height, math.ceil((y - offset_y + height) * scale_y))
        if x1 > x0 and y1 > y0:
            draw.rectangle([x0, y0, x1 - 1, y1 - 1], fill=fill)
    out = BytesIO()
    if img_format == "JPEG":
        img.save(out, format="JPEG", quality=85)
    else:
        img.save(out, format=img_format)
    return out.getvalue()


class VaultSecretsScreenshotMask(ScreenshotMask):
    captures_lossless_png: ClassVar[bool] = True
    DEFAULT_MASK_TIMEOUT_S: ClassVar[float] = 5.0

    def __init__(self, vault: BaseVault, *, mask_timeout_s: float = DEFAULT_MASK_TIMEOUT_S) -> None:
        self.vault: BaseVault = vault
        self.mask_timeout_s: float = mask_timeout_s

    def _resolve_capture_viewport(self, page: Page, isolated_vp: _ViewportMetrics | None) -> _ViewportMetrics:
        """Use configured `page.viewport_size` when present (matching Playwright's mobile capture bounds),
        falling back to isolated-world viewport metrics for `no_viewport=True`, and failing closed otherwise.
        """
        vp = page.viewport_size
        if vp is not None and vp["width"] > 0 and vp["height"] > 0:
            if isolated_vp is not None:
                _, _, ox, oy, scale = isolated_vp
                return (float(vp["width"]), float(vp["height"]), ox, oy, scale)
            return (float(vp["width"]), float(vp["height"]), 0.0, 0.0, 1.0)
        if isolated_vp is not None:
            return isolated_vp
        raise Error("Cannot determine trusted viewport bounds for vault screenshot masking")

    async def _collect_iframe_box(
        self,
        frame: Frame,
        masked_top_iframes: set[Frame],
        frame_masks: Callable[[], Awaitable[list[tuple[_MaskBox, _MaskBox]]]],
    ) -> _MaskBox | None:
        top_child = _top_level_child_frame(frame)
        if top_child in masked_top_iframes:
            return None
        masked_top_iframes.add(top_child)
        frame_el: ElementHandle | None = None
        box: _MaskBox | None = None
        try:
            # Redact the outermost iframe box in main-frame coordinates so cross-origin borders,
            # padding, and CSS transforms/scales are always covered without touching frame JS.
            frame_el = await top_child.frame_element()
            raw_box = await frame_el.bounding_box()
            if raw_box is not None and raw_box["width"] > 0 and raw_box["height"] > 0:
                box = _canonical_box(raw_box["x"], raw_box["y"], raw_box["width"], raw_box["height"])
        except PlaywrightTimeoutError:
            raise
        except _DRIVER_ERRORS:
            if top_child.is_detached() or frame.is_detached():
                return None
            raise
        finally:
            if frame_el is not None:
                try:
                    await frame_el.dispose()
                except _DRIVER_ERRORS:
                    pass
        if box is None or not _is_isolated_reader(frame):
            return box
        # Grow it to where the main frame draws that frame element's pixels (a drop shadow or reflection of an element
        # it sits in). The driver's box and the isolated read agree on the element; when none matches, every frame
        # element's painted box is kept.
        masks = await frame_masks()
        matched = [painted for own, painted in masks if all(abs(a - b) <= 1 for a, b in zip(own, box))]
        for painted in matched or [painted for _, painted in masks]:
            box = _union_box(box, painted)
        return box

    async def _scan_secret_boxes(
        self,
        page: Page,
        secrets: SecretMatcher,
        *,
        start_watches: bool = False,
        active_watches: dict[Frame, _FrameWatchHandle] | None = None,
    ) -> tuple[list[_MaskBox], set[Frame], _ViewportMetrics | None, bool]:
        boxes: list[_MaskBox] = []
        child_frames: set[Frame] = set()
        masked_top_iframes: set[Frame] = set()
        main_viewport: _ViewportMetrics | None = None
        any_changed = False
        started_watches: list[_FrameWatchHandle] = []
        main_frame_masks: list[list[tuple[_MaskBox, _MaskBox]]] = []

        async def frame_masks() -> list[tuple[_MaskBox, _MaskBox]]:
            if not main_frame_masks:
                main_frame_masks.append(await _read_frame_masks(page.main_frame))
            return main_frame_masks[0]

        try:
            async with asyncio.timeout(self.mask_timeout_s):
                for frame in page.frames:
                    if frame.parent_frame is not None and frame.is_detached():
                        continue
                    try:
                        if start_watches and active_watches is not None:
                            inputs, viewport, watch = await _start_frame_watch(frame)
                            if watch is not None:
                                active_watches[frame] = watch
                                started_watches.append(watch)
                            changed = False
                        elif active_watches is not None and frame in active_watches:
                            watch = active_watches[frame]
                            inputs, viewport, changed = await watch.stop_and_read()
                            del active_watches[frame]
                        else:
                            inputs, viewport, _ambiguous = await _read_frame_inputs(frame)
                            changed = False
                    except PlaywrightTimeoutError:
                        raise
                    except _DRIVER_ERRORS:
                        if frame.parent_frame is not None and frame.is_detached():
                            continue
                        raise

                    any_changed = any_changed or changed
                    holding = _secret_holding_indices(secrets, inputs)
                    if frame.parent_frame is None:
                        main_viewport = viewport
                    if _is_utility_reader(frame):
                        if frame.parent_frame is not None:
                            child_frames.add(frame)
                        # Firefox: no isolated world to measure where the page draws a secret's pixels in (a shadow,
                        # filter or reflection can put a copy anywhere), so a secret on screen masks everything
                        if (frame.parent_frame is not None and holding) or any(
                            inputs[i][1] is not None for i in holding
                        ):
                            boxes.append(_WHOLE_SCREENSHOT)
                    elif frame.parent_frame is None:
                        boxes.extend(box for i, (_, box) in enumerate(inputs) if box is not None and i in holding)
                    else:
                        child_frames.add(frame)
                        if holding:
                            iframe_box = await self._collect_iframe_box(frame, masked_top_iframes, frame_masks)
                            if iframe_box is not None:
                                boxes.append(iframe_box)
        except TimeoutError as exc:
            await _close_watches(started_watches, timeout_s=min(1.0, self.mask_timeout_s))
            raise PlaywrightTimeoutError(f"Timed out masking vault secrets after {self.mask_timeout_s}s") from exc
        except BaseException:
            await _close_watches(started_watches, timeout_s=min(1.0, self.mask_timeout_s))
            raise
        boxes.sort()
        return boxes, child_frames, main_viewport, any_changed

    @override
    async def mask(self, page: Page) -> list[Locator]:
        secrets = SecretMatcher(self.vault.get_replacement_map())
        if not secrets:
            return []

        locators: list[Locator] = []
        try:
            async with asyncio.timeout(self.mask_timeout_s):
                for frame in page.frames:
                    if frame.parent_frame is not None and frame.is_detached():
                        continue
                    input_locator = frame.locator(_MASKABLE_SELECTOR)
                    try:
                        # Passive isolated-world read: no DOM mutations, no target-marker events, no secrets in JS.
                        inputs, _viewport, ambiguous = await _read_frame_inputs(frame)
                    except PlaywrightTimeoutError:
                        raise
                    except _DRIVER_ERRORS:
                        if frame.parent_frame is not None and frame.is_detached():
                            continue
                        raise
                    holding = _secret_holding_indices(secrets, inputs)
                    if ambiguous:
                        if holding:
                            locators.append(input_locator)
                    else:
                        locators.extend(input_locator.nth(i) for i in sorted(holding))
        except TimeoutError as exc:
            raise PlaywrightTimeoutError(f"Timed out masking vault secrets after {self.mask_timeout_s}s") from exc
        return locators

    @override
    async def capture(
        self,
        page: Page,
        take_screenshot: Callable[[list[Locator]], Awaitable[bytes]],
    ) -> bytes:
        secrets = SecretMatcher(self.vault.get_replacement_map())
        if not secrets:
            return await take_screenshot([])

        active_watches: dict[Frame, _FrameWatchHandle] = {}
        try:
            pre_boxes, pre_children, pre_vp, _ = await self._scan_secret_boxes(
                page, secrets, start_watches=True, active_watches=active_watches
            )
            # Paint pixel masks in Python rather than injecting Playwright DOM overlays so neither the main document
            # nor any child frame can observe a vault-match oracle.
            raw_bytes = await take_screenshot([])
            post_boxes, post_children, post_vp, transient_change = await self._scan_secret_boxes(
                page, secrets, active_watches=active_watches
            )
            # Any watch left in `active_watches` belonged to a frame that detached during capture.
            detached_during_capture = bool(active_watches)
        finally:
            await _close_watches(list(active_watches.values()), timeout_s=min(1.0, self.mask_timeout_s))
            active_watches.clear()

        if (
            transient_change
            or detached_during_capture
            or pre_boxes != post_boxes
            or pre_children != post_children
            or pre_vp != post_vp
        ):
            raise Error("Vault credential input layout changed during screenshot capture")
        if not pre_boxes:
            return raw_bytes
        vw, vh, ox, oy, scale = self._resolve_capture_viewport(page, pre_vp)
        return _apply_pixel_masks(raw_bytes, pre_boxes, vw, vh, ox, oy, scale)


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
