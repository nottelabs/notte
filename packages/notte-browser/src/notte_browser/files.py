# BrowserWindow is imported only for annotations; snapshot imports is_raw_file locally.
# pyright: reportImportCycles=false

from __future__ import annotations

import base64
import json
import os
import tempfile
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import urlsplit

from notte_core.actions import DownloadFileAction, UploadFileAction
from notte_core.logging import logger
from notte_core.raw_file import (
    DEFAULT_RAW_FILE_SELECTORS,
    get_file_ext,
    get_filename,
    sanitize_download_filename,
)
from notte_core.snapshot import BrowserSnapshot
from notte_core.storage import BaseStorage

from notte_browser.action_hooks import notify_pointer_moved
from notte_browser.dom.locate import locate_element, locate_file_upload_element, selectors_through_shadow_dom
from notte_browser.download_refetch import RefetchResponse, fetch_public, is_remote_browser, parse_set_cookies
from notte_browser.driver import CDPSession, Frame, Locator, Request, evaluate_in_main_world
from notte_browser.errors import (
    DownloadRedirectedError,
    FailedToDownloadFileError,
    FailedToGetFileError,
    FailedToUploadFileError,
    NoStorageObjectProvidedError,
)
from notte_browser.js import script
from notte_browser.touch import click_or_tap, is_touch_page, tap

if TYPE_CHECKING:
    from notte_browser.window import BrowserWindow


def is_raw_file(window: BrowserWindow) -> bool:
    if window.goto_response is None:
        return get_file_ext(headers=None, url=window.page.url) is not None

    if window.goto_response.url != window.page.url:
        window.goto_response = None
        return is_raw_file(window)

    return (
        "content-type" in window.goto_response.headers
        and "text/html" not in window.goto_response.headers["content-type"]
    )


def _raise_on_redirect(url: str, status: int) -> None:
    """Reject a redirect when re-fetching a download.

    `page.url` and `download.url` are already the final URLs the browser landed on, so the
    re-fetch (`max_redirects=0`) must not move on to another URL with the page's cookies.
    """
    if 300 <= status < 400:
        raise DownloadRedirectedError(url, status)


# How long the raw file re-fetch may take: Playwright's default request timeout.
_RAW_REFETCH_TIMEOUT_MS = 30_000.0

# Headers of the browser's own request that do not carry over to the re-fetch: pseudo-headers, the
# encodings the browser decodes (HTTPX asks for its own), conditional and partial requests.
_BROWSER_ONLY_HEADERS = frozenset(
    {
        "accept-encoding",
        "range",
        "if-range",
        "if-match",
        "if-none-match",
        "if-modified-since",
        "if-unmodified-since",
        "proxy-authorization",
    }
)


async def _browser_user_agent(window: BrowserWindow) -> str | None:
    if window.options.user_agent:
        return window.options.user_agent
    try:
        user_agent = await window.page.evaluate("() => navigator.userAgent")
    except Exception:
        return None
    return user_agent if isinstance(user_agent, str) else None


def _headers_of_browser_request(request: Request) -> dict[str, str]:
    """The headers of the browser's own request for the URL: the context's current extra headers, an
    explicit `Cookie` header among them, the cookies the browser sent and its user agent."""
    return {
        name: value
        for name, value in request.headers.items()
        if not name.startswith(":") and name.lower() not in _BROWSER_ONLY_HEADERS
    }


def _has_header(headers: dict[str, str], name: str) -> bool:
    return any(key.lower() == name for key in headers)


async def _remote_refetch_headers(window: BrowserWindow, url: str, browser_request: Request | None) -> dict[str, str]:
    """The headers of the re-fetch: the context's current extra headers, the user agent and the cookies.

    Playwright gives no way to read a context's current extra headers, so they are the headers of the
    browser's own request for the same URL when there is one (a navigation that loaded the raw file, or
    the one a click turned into a download), else the session's configured headers. Without a `Cookie`
    header, the context's cookies for the URL are sent, as Playwright's request context sends them.
    """
    if browser_request is not None:
        headers = _headers_of_browser_request(browser_request)
    else:
        headers = dict(window.options.extra_http_headers or {})
        if not _has_header(headers, "user-agent") and (user_agent := await _browser_user_agent(window)):
            headers["User-Agent"] = user_agent
    if not _has_header(headers, "cookie"):
        cookies = await window.page.context.cookies([url])
        if jar := "; ".join(f"{c.get('name', '')}={c.get('value', '')}" for c in cookies if c.get("name")):
            headers["Cookie"] = jar
    return headers


async def _apply_set_cookies(window: BrowserWindow, url: str, set_cookies: tuple[str, ...]) -> None:
    """Write the answer's cookies back to the browser, as Playwright's request context does."""
    host = urlsplit(url).hostname or ""
    for cookie in parse_set_cookies(url, set_cookies):
        # A domain without a leading dot sets a host-only cookie, as the header without `Domain` does.
        domain = f".{cookie.domain}" if cookie.domain is not None else host
        if cookie.deletes:
            await window.page.context.clear_cookies(name=cookie.name, domain=domain, path=cookie.path)
            continue
        entry: dict[str, str | float | bool] = {
            "name": cookie.name,
            "value": cookie.value,
            "domain": domain,
            "path": cookie.path,
            "secure": cookie.secure,
            "httpOnly": cookie.http_only,
        }
        if cookie.expires is not None:
            entry["expires"] = cookie.expires
        if cookie.same_site is not None:
            entry["sameSite"] = cookie.same_site
        await window.page.context.add_cookies([entry])  # pyright: ignore[reportArgumentType]


async def refetch_download(
    window: BrowserWindow, url: str, timeout_ms: float, browser_request: Request | None = None
) -> RefetchResponse:
    """Fetch a download's URL again from this process, without following redirects.

    Every re-fetch of a page-reported URL goes through here. A browser on this machine (launched
    here, or reached on loopback) shares its network, so Playwright's request context fetches it
    with the page's cookies. A browser reached over any other `cdp_url` can sit on another network
    and report any URL, so the request goes only to a public address, the one that was checked
    (`download_refetch`), with the headers that request context would have sent, and its cookies are
    written back. `browser_request` is the browser's own request for `url`, when known.
    """
    if not is_remote_browser(window.options.cdp_url):
        # page.request shares cookies/auth with the page, so same-origin protected downloads work.
        resp = await window.page.request.get(url, max_redirects=0, timeout=timeout_ms)
        return RefetchResponse(status=resp.status, headers=resp.headers, body=await resp.body())
    response = await fetch_public(
        url, headers=await _remote_refetch_headers(window, url, browser_request), timeout_s=timeout_ms / 1000
    )
    await _apply_set_cookies(window, url, response.set_cookies)
    return response


def _goto_request(window: BrowserWindow, url: str) -> Request | None:
    response = window.goto_response
    request = getattr(response, "request", None)
    return request if isinstance(request, Request) and request.url == url else None


async def download_raw_file(window: BrowserWindow) -> tuple[bytes, str]:
    if not is_raw_file(window):
        raise ValueError("Page is not a file")
    resp = await refetch_download(
        window, window.page.url, _RAW_REFETCH_TIMEOUT_MS, browser_request=_goto_request(window, window.page.url)
    )
    _raise_on_redirect(window.page.url, resp.status)

    filename = get_filename(resp.headers, window.page.url)
    return resp.body, filename


# Page-side implementation: js/blob_capture_hook.js
_BLOB_CAPTURE_HOOK = script("blob_capture_hook.js")

_BLOB_CAPTURE_DISPOSE = "window.__notte_blob_capture?.dispose?.()"

# Page-side implementation: js/blob_read.js
_BLOB_READ_SCRIPT = script("blob_read.js")


async def _main_world_evaluate(cdp: CDPSession, expression: str, await_promise: bool = False) -> Any:
    """Evaluate an expression in the page's main world and return its value."""
    raw_response = cast(
        "object",
        await cdp.send(  # pyright: ignore [reportUnknownMemberType]
            "Runtime.evaluate",
            {"expression": expression, "awaitPromise": await_promise, "returnByValue": True},
        ),
    )
    response = cast("dict[str, Any]", raw_response) if isinstance(raw_response, dict) else {}
    raw_exception_details: Any = response.get("exceptionDetails")
    if isinstance(raw_exception_details, dict):
        exception_details = cast("dict[str, Any]", raw_exception_details)
        raw_exception: Any = exception_details.get("exception")
        exception = cast("dict[str, Any]", raw_exception) if isinstance(raw_exception, dict) else None
        description = exception.get("description") if exception is not None else None
        message = description if isinstance(description, str) else exception_details.get("text", "unknown error")
        raise RuntimeError(f"CDP Runtime.evaluate failed: {message}")
    result: Any = response.get("result")
    if not isinstance(result, dict):
        return None
    return cast("dict[str, Any]", result).get("value")


async def _resolve_locator_frame(locator: Locator) -> Frame:
    """Return the frame containing a locator without retaining its element handle."""
    handle = await locator.element_handle()
    try:
        frame = await handle.owner_frame()
    finally:
        await handle.dispose()
    if frame is None:
        raise FailedToDownloadFileError()
    return frame


def _should_persist_download(*, manually_fetched: bool, captures_browser_downloads: bool) -> bool:
    """Return whether the file helper owns persistence for a downloaded file."""
    return manually_fetched or not captures_browser_downloads


def _resolve_download_path(download_dir: str, filename: str) -> Path:
    """Sanitize a download filename and ensure the resolved path stays inside `download_dir`."""
    safe_name = sanitize_download_filename(filename)
    if safe_name is None:
        raise FailedToDownloadFileError()
    download_root = Path(download_dir).resolve()
    file_path = Path(download_dir) / safe_name
    resolved = file_path.resolve()
    if resolved == download_root or not resolved.is_relative_to(download_root):
        raise FailedToDownloadFileError()
    return file_path


_MAX_DOWNLOAD_NAME_ATTEMPTS = 1000
# Most file systems limit a name to 255 bytes.
_MAX_NAME_BYTES = 255


def _numbered_name(stem: str, suffix: str, number: int) -> str:
    """`stem (number)suffix`, shortened so the name fits in `_MAX_NAME_BYTES`.

    The stem is cut first, keeping the extension. When the extension alone
    leaves no room, the whole name is cut and the number goes at its end.
    Cuts fall on character boundaries.
    """
    tail = f" ({number}){suffix}"
    room = _MAX_NAME_BYTES - len(tail.encode())
    if room >= 1:
        short = stem.encode()[:room].decode(errors="ignore") or "_"
        return f"{short}{tail}"
    number_tail = f" ({number})"
    whole = f"{stem}{suffix}".encode()[: _MAX_NAME_BYTES - len(number_tail.encode())]
    return f"{whole.decode(errors='ignore')}{number_tail}"


def _write_new_download(file_path: Path, data: bytes) -> Path:
    """Write a download under a new name in its directory and return the path used.

    The page chooses the name, so an entry that already has it, a symlink
    included, is never replaced or written through: like a browser, the
    download is saved as `name (1).ext`, `name (2).ext` and so on instead.

    The bytes are written to a private temporary file first and published with
    a hard link, which fails if the name exists and does not follow a symlink.
    A failed write therefore never touches the published name. Where hard links
    are unavailable, the staged copy is removed and the name is created with
    O_EXCL and written in place.
    """
    stem, suffix = file_path.stem, file_path.suffix
    descriptor, staged_name = tempfile.mkstemp(dir=file_path.parent, prefix=".notte-download-")
    staged: Path | None = Path(staged_name)
    try:
        with os.fdopen(descriptor, "wb") as output:
            _ = output.write(data)
        for attempt in range(_MAX_DOWNLOAD_NAME_ATTEMPTS):
            candidate = file_path if attempt == 0 else file_path.with_name(_numbered_name(stem, suffix, attempt))
            if staged is not None:
                try:
                    os.link(staged, candidate)
                except FileExistsError:
                    continue
                except OSError:
                    # No hard links here: drop the staged copy, so the bytes
                    # are on disk once, and write each candidate in place.
                    staged.unlink(missing_ok=True)
                    staged = None
                else:
                    return candidate
            if _create_exclusive(candidate, data):
                return candidate
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
    raise FailedToDownloadFileError()


def _create_exclusive(candidate: Path, data: bytes) -> bool:
    """Create `candidate` with O_EXCL and write `data`; False if the name is taken.

    Used only where hard links are unavailable. A failed write removes the file
    it created unless another writer has replaced it since; the check and the
    removal are separate steps, so that is narrowed, not ruled out.
    """
    try:
        output = open(candidate, "xb")  # noqa: SIM115 - closed below, removed on failure
    except FileExistsError:
        return False
    created = os.fstat(output.fileno())
    try:
        with output:
            _ = output.write(data)
    except BaseException:
        try:
            current = os.lstat(candidate)
        except FileNotFoundError:
            pass
        else:
            if (current.st_dev, current.st_ino) == (created.st_dev, created.st_ino):
                candidate.unlink()
        raise
    return True


async def _evaluate_blob_expression(
    frame: Frame,
    expression: str,
    *,
    cdp: CDPSession | None = None,
    await_promise: bool = False,
) -> Any:
    """Evaluate Blob capture code in the frame that owns the clicked locator."""
    if cdp is not None:
        return await _main_world_evaluate(cdp, expression, await_promise=await_promise)
    return await evaluate_in_main_world(frame, expression)


async def upload_file(
    window: BrowserWindow,
    locator: Locator,
    action: UploadFileAction,
    remaining_ms: Callable[[], float],
    prev_snapshot: BrowserSnapshot | None,
    *,
    storage: BaseStorage | None,
    verbose: bool = False,
) -> bool:
    """Upload a file; return whether the bounding-box fallback completed the action."""
    file_path = action.file_path
    if storage is None or storage.upload_dir is None:
        raise NoStorageObjectProvidedError(action.name())

    file_chooser_flag = False
    upload_file_path = await storage.get_file(file_path)

    if upload_file_path is None:
        raise FailedToGetFileError(action.id, file_path)

    if prev_snapshot is not None:
        locator_node = prev_snapshot.dom_node.find(action.id)

        if locator_node is not None and locator_node.attributes is not None:
            clickable_els = ["button", "a"]

            # To Do:
            # try except for file chooser with set input files fallback
            # drag and drop handler
            # use validation within action to improve handling?
            # change action to take list of file paths for simul multiple file upload?

            if locator_node.attributes.tag_name in clickable_els:
                if verbose:
                    logger.info("Attempting file chooser detection")
                async with window.page.expect_file_chooser(timeout=remaining_ms()) as fc:
                    await click_or_tap(window.page, locator, remaining_ms())
                file_chooser = await fc.value
                await file_chooser.set_files(upload_file_path)
                file_chooser_flag = True
            else:
                new_locator_node = None

                try:
                    new_locator_node = locate_file_upload_element(locator_node)
                except Exception as e:
                    logger.info(f"Unknown error in locate_file_upload_element: {e}")

                if verbose:
                    logger.info("Tried to locate file upload input")

                if new_locator_node is not None and new_locator_node.id != locator_node.id:
                    if verbose and new_locator_node.attributes is not None:
                        logger.info(
                            f"Found input element! {new_locator_node.attributes.tag_name}, {new_locator_node.attributes.id_name if new_locator_node.attributes.id_name is not None else None}, {new_locator_node.type}"
                        )
                    selectors = new_locator_node.computed_attributes.selectors

                    if selectors is not None:
                        if selectors.in_shadow_root:
                            if verbose:
                                logger.info(
                                    f"🔍 Resolving shadow root selectors for {new_locator_node.id} ({new_locator_node.text})"
                                )
                            selectors = selectors_through_shadow_dom(new_locator_node)

                        locator = await locate_element(window.page, selectors)

    if not file_chooser_flag:
        try:
            if verbose:
                logger.info("Trying to set files")
            await locator.set_input_files(files=[upload_file_path], timeout=remaining_ms())
        except Exception as e:
            if "Node is not an HTMLInputElement" in str(e):
                # this is a special case where the element cannot be clicked on
                # try to go to the root element throught the element bounding boxes and click on it
                bbox = await locator.bounding_box(timeout=remaining_ms())
                if bbox is None:
                    raise FailedToUploadFileError(
                        action_id=action.id,
                        file_path=file_path,
                        error=e,
                    )
                # click on the center of the element
                try:
                    async with window.page.expect_file_chooser(timeout=remaining_ms()) as fc_info:
                        point = (bbox["x"] + bbox["width"] * 0.54, bbox["y"] + bbox["height"] * 0.35)
                        if await is_touch_page(window.page):
                            await tap(window.page, point)
                        else:
                            await window.page.mouse.click(*point)
                            notify_pointer_moved(window.page, point)
                        fc = await fc_info.value
                        await fc.set_files(upload_file_path, timeout=remaining_ms())
                        return True
                except Exception:
                    logger.warning("Error setting files through bounding box...")
            else:
                logger.warning(f"Error setting files: {traceback.format_exc()}")
            raise FailedToUploadFileError(
                action_id=action.id,
                file_path=file_path,
                error=e,
            )
    return False


async def download_file(
    window: BrowserWindow,
    locator: Locator,
    action: DownloadFileAction,
    remaining_ms: Callable[[], float],
    *,
    storage: BaseStorage | None,
) -> None:
    assert action.selectors is not None
    if storage is None or storage.download_dir is None:
        raise NoStorageObjectProvidedError(action.name())

    manually_fetched = is_raw_file(window)
    if manually_fetched:
        file_content, filename = await download_raw_file(window)
        file_path = _write_new_download(_resolve_download_path(storage.download_dir, filename), file_content)
        logger.info(f"Saved raw file with this filename: {file_path.name}")

    elif action.selectors.playwright_selector in DEFAULT_RAW_FILE_SELECTORS:
        raise ValueError(
            f"Action: '{action.name()}' with selector='{action.selectors.playwright_selector}' can only be performed on RAW files urls but url='{window.page.url}'"
        )
    else:
        # Install the blob-capture hook before the click so any
        # URL.createObjectURL call inside the click handler has
        # its Blob retained in our side map.
        blob_frame = await _resolve_locator_frame(locator)
        is_main_frame = blob_frame == window.page.main_frame
        cdp = (
            await window.page.context.new_cdp_session(window.page)
            if window.is_chromium_based and is_main_frame
            else None
        )
        try:
            # CDP's default Runtime.evaluate context is the main
            # frame. For iframe locators (including cross-origin
            # frames), Frame.evaluate targets the owning frame's
            # main world directly. Firefox also uses this path.
            _ = await _evaluate_blob_expression(blob_frame, _BLOB_CAPTURE_HOOK, cdp=cdp)

            # The browser's own request for the download, whose headers the re-fetch of a remote browser repeats.
            requests: list[Request] = []

            def record_request(request: Request) -> None:
                requests.append(request)

            window.page.context.on("request", record_request)
            try:
                async with window.page.expect_download(timeout=remaining_ms()) as dw:
                    await click_or_tap(window.page, locator, remaining_ms())
                download = await dw.value
            finally:
                window.page.context.remove_listener("request", record_request)

            dl_url = download.url
            if dl_url.startswith("blob:"):
                expression = f"({_BLOB_READ_SCRIPT})({json.dumps(dl_url)})"
                value = await _evaluate_blob_expression(
                    blob_frame,
                    expression,
                    cdp=cdp,
                    await_promise=True,
                )
                b64 = value if isinstance(value, str) else None
                if b64 is None:
                    raise FailedToDownloadFileError()
                file_bytes = base64.b64decode(b64)
            else:
                browser_request = next((request for request in reversed(requests) if request.url == dl_url), None)
                resp = await refetch_download(window, dl_url, remaining_ms(), browser_request=browser_request)
                _raise_on_redirect(dl_url, resp.status)
                if resp.status >= 400:
                    raise FailedToDownloadFileError()
                file_bytes = resp.body
        finally:
            try:
                _ = await _evaluate_blob_expression(blob_frame, _BLOB_CAPTURE_DISPOSE, cdp=cdp)
            except Exception as e:
                logger.warning(f"Failed to dispose the Blob capture hook: {e}")
            finally:
                if cdp is not None:
                    await cdp.detach()

        if not file_bytes:
            raise FailedToDownloadFileError()

        # Sanitize: Playwright does not strip path separators from
        # Content-Disposition-derived filenames, so a malicious
        # header can escape download_dir. Take basename only and
        # verify the resolved path stays inside download_dir.
        # The name is the page's too: never replace or follow what is there.
        file_path = _write_new_download(
            _resolve_download_path(storage.download_dir, download.suggested_filename), file_bytes
        )

    # Raw URLs are fetched and written by the file helper itself; no
    # browser download event is emitted for an out-of-band collector
    # to capture. Native click downloads do emit such an event, so a
    # collector-backed storage must remain the sole ingester there to
    # avoid creating duplicate catalog entries.
    if _should_persist_download(
        manually_fetched=manually_fetched,
        captures_browser_downloads=storage.captures_browser_downloads,
    ):
        res = await storage.set_file(str(file_path))
        if not res:
            raise FailedToDownloadFileError()
