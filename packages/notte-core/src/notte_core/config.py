import errno
import json
import os
import subprocess
import sys
import tempfile
import threading
import tomllib
import weakref
from enum import StrEnum
from pathlib import Path
from typing import IO, Any, Literal, Required, Self, Unpack

from pydantic import BaseModel, Field, computed_field
from typing_extensions import TypedDict, override

from notte_core import set_logger_mode
from notte_core.errors import ErrorMode
from notte_core.logging import logger

DEFAULT_CONFIG_PATH = Path(__file__).parent / "config.toml"

if not DEFAULT_CONFIG_PATH.exists():
    raise FileNotFoundError(f"Config file not found: {DEFAULT_CONFIG_PATH}")


class CookieDict(TypedDict, total=False):
    """
    Cookie dictionary as returned by the session.get_cookies() method.
    """

    name: Required[str]
    value: Required[str]
    domain: Required[str]
    path: Required[str]
    httpOnly: Required[bool]
    expirationDate: float | None
    hostOnly: bool | None
    sameSite: Literal["Lax", "None", "Strict"] | None
    secure: bool | None
    session: bool | None
    storeId: str | None
    expires: float | None
    partitionKey: str | None


class PlaywrightProxySettings(TypedDict, total=False):
    server: str
    bypass: str | None
    username: str | None
    password: str | None


BrowserType = Literal["chromium", "chrome", "firefox", "chrome-nightly", "chrome-turbo"]


class BrowserBackend(StrEnum):
    PLAYWRIGHT = "playwright"
    PATCHRIGHT = "patchright"


PerceptionType = Literal["fast", "deep"]


class RaiseCondition(StrEnum):
    """How to raise an error when the agent fails to complete a step.

    Either immediately upon failure, after retry, or never.
    """

    IMMEDIATELY = "immediately"
    RETRY = "retry"
    NEVER = "never"


class NotteConfigDict(TypedDict, total=False):
    # [log]
    verbose: bool
    logging_mode: ErrorMode

    # [browser]
    headless: bool
    user_agent: str | None
    viewport_width: int | None
    viewport_height: int | None
    cdp_url: str | None
    browser_type: BrowserType
    browser_backend: BrowserBackend
    web_security: bool
    custom_devtools_frontend: str | None
    debug_port: int | None
    chrome_args: list[str] | None
    raise_on_session_execution_failure: bool
    evaluate_js_max_result_bytes: int
    evaluate_js_max_result_values: int

    # [error]
    raise_condition: RaiseCondition

    # [proxy]
    proxy_host: str | None
    proxy_username: str | None
    proxy_password: str | None
    proxy_bypass: str | None

    # [dom_parsing]
    highlight_elements: bool
    focus_element: int
    viewport_expansion: int
    enable_pointer_elements: bool

    # [playwright wait/timeout]
    timeout_goto_ms: int
    timeout_default_ms: int
    timeout_action_ms: int
    timeout_evaluate_js_ms: int
    wait_retry_snapshot_ms: int
    wait_short_ms: int
    empty_page_max_retry: int

    # [misc]
    enable_profiling: bool


class TomlConfig(BaseModel):
    @classmethod
    def from_toml(cls, **data: Unpack[NotteConfigDict]) -> Self:
        """Load settings from a TOML file."""

        # load default config
        with DEFAULT_CONFIG_PATH.open("rb") as f:
            toml_data = tomllib.load(f)

        path = os.getenv("NOTTE_CONFIG_PATH")

        if path is not None:
            path = Path(path)
            if not path.exists():
                raise FileNotFoundError(f"Config file not found: {path}")

            # load external config
            with path.open("rb") as f:
                external_toml_data = tomllib.load(f)

            # Config files written for older versions may still set keys that were removed (e.g. the
            # agent and LLM settings of notte 1.x): warn and skip them instead of failing.
            unknown = sorted(set(external_toml_data) - set(cls.model_fields))
            if unknown:
                logger.warning(f"Ignoring unknown keys in config file {path}: {', '.join(unknown)}")
                external_toml_data = {k: v for k, v in external_toml_data.items() if k not in unknown}

            # merge configs
            toml_data = {**toml_data, **external_toml_data}
        toml_data = {**toml_data, **data}

        return cls.model_validate(toml_data)


class NotteConfig(TomlConfig):
    class Config:
        # frozen config
        frozen: bool = True
        extra: str = "forbid"

    # [log]
    verbose: bool
    logging_mode: ErrorMode

    # [browser]
    headless: bool
    user_agent: str | None = None
    viewport_width: int | None = None
    viewport_height: int | None = None
    cdp_url: str | None = None
    browser_type: BrowserType
    browser_backend: BrowserBackend
    web_security: bool
    custom_devtools_frontend: str | None = None
    debug_port: int | None = None
    chrome_args: list[str] | None = None
    raise_on_session_execution_failure: bool
    evaluate_js_max_result_bytes: int = Field(default=16 * 1024 * 1024, gt=0)
    evaluate_js_max_result_values: int = Field(default=50_000, gt=0)

    # [error]
    raise_condition: RaiseCondition

    # [proxy]
    proxy_host: str | None = None
    proxy_username: str | None = None
    proxy_password: str | None = None
    proxy_bypass: str | None = None

    # [dom_parsing]
    highlight_elements: bool
    focus_element: int
    viewport_expansion: int
    enable_pointer_elements: bool

    # [playwright wait/timeout]
    timeout_goto_ms: int
    timeout_default_ms: int
    timeout_action_ms: int
    timeout_evaluate_js_ms: int
    wait_retry_snapshot_ms: int
    wait_short_ms: int
    empty_page_max_retry: int

    # [misc]
    enable_profiling: bool

    @override
    def model_post_init(self, context: Any, /) -> None:
        set_logger_mode(self.logging_mode)

    @computed_field
    @property
    def playwright_proxy(self) -> PlaywrightProxySettings | None:
        if self.proxy_host is None:
            return None

        return PlaywrightProxySettings(
            server=self.proxy_host,
            bypass=self.proxy_bypass,
            username=self.proxy_username,
            password=self.proxy_password,
        )


# DESIGN CHOICES after discussion with the leo
# 1. flat config structure with comments like # [browser] to structure the file
# 2. Root config structure should be global for all packages (notte-core, notte-sdk, notte-browser) and should therefore be put in notte-core
# 3. Users that want extra config options can create their own config file and pass it to the from_toml method. The rule is that the new params override the defaul one
#### -> This is very good because we can enforce headless=True on the CICD and docker images with this without breaking the config for the users
# 4. If some components require a parameter to be set to a certain value, we can add a model_validator to the config class that will check that the parameter is set to the correct value.


config = NotteConfig.from_toml()


def _cookie_identity(cookie: CookieDict) -> tuple[object, object, object, object]:
    return (cookie.get("name"), cookie.get("domain"), cookie.get("path"), cookie.get("partitionKey"))


def create_or_append_cookies_to_file(cookie_file: Path, cookies: list[CookieDict]) -> None:
    """Merge `cookies` into the JSON list stored in `cookie_file`, one entry per cookie.

    Sessions load the file when they start, so the browser's jar on stop repeats the
    cookies it loaded: appending them blindly duplicated the whole file on every stop.
    Merging (rather than overwriting) keeps cookies another session saved to the same
    file in the meantime. A cookie is identified by name, domain, path and partition
    key; the newest value wins.
    """
    logger.info(f"🍪 Automatically saving cookies to {cookie_file}")
    # Sessions sharing one cookie file can stop at once (async stops save from worker threads):
    # without the lock both read the same cookies and the later write drops the earlier one's.
    # The lock is per process; a file shared between processes still needs an external lock.
    with _cookie_file_lock(cookie_file):
        _refuse_symlink(cookie_file)
        existing: list[CookieDict] = []
        try:
            # O_NOFOLLOW: a symlink swapped in after the check above is refused, not read.
            fd = os.open(cookie_file, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        except FileNotFoundError:
            pass
        except OSError as error:
            if error.errno == errno.ELOOP:
                raise _symlink_error(cookie_file) from error
            raise
        else:
            with os.fdopen(fd, "r", encoding="utf-8") as f:
                existing = json.load(f)
        merged = {_cookie_identity(cookie): cookie for cookie in [*existing, *cookies]}
        write_private_file(cookie_file, json.dumps(list(merged.values())))


# Weak values: a lock lives only while a save holds it or waits for it.
_cookie_file_locks: weakref.WeakValueDictionary[str, threading.Lock] = weakref.WeakValueDictionary()
_cookie_file_locks_guard = threading.Lock()


def _reset_cookie_file_locks() -> None:
    # A lock a parent thread held at the fork would never be released in the child.
    global _cookie_file_locks, _cookie_file_locks_guard
    _cookie_file_locks = weakref.WeakValueDictionary()
    _cookie_file_locks_guard = threading.Lock()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_reset_cookie_file_locks)


def _cookie_file_lock(path: Path) -> threading.Lock:
    # Key on the resolved folder, as the writer does, so two names for one file share a lock.
    key = os.path.join(os.path.realpath(path.parent), path.name)
    with _cookie_file_locks_guard:
        lock = _cookie_file_locks.get(key)
        if lock is None:
            lock = _cookie_file_locks[key] = threading.Lock()
        return lock


def _symlink_error(path: Path) -> ValueError:
    return ValueError(f"Refusing to write cookies through the symlink {path}: pass the path of a regular file")


def _refuse_symlink(path: Path) -> None:
    if path.is_symlink():
        raise _symlink_error(path)


def open_private_file(path: str | os.PathLike[str], *, exclusive: bool = False) -> IO[bytes]:
    """Open `path` for writing bytes, as a file only its owner can read or write.

    Session files (downloads, replays, cookies) can hold what a page showed, so they are
    never left readable by other local users, whatever the umask. A new file is created
    with mode 0600; an existing one is truncated and made 0600 too, unless `exclusive`,
    which refuses any existing entry, a symlink included (`FileExistsError`).
    Windows has no mode bits: the file gets the folder's permissions there. On macOS a new
    file also gets the ACL entries its folder passes to new files, which mode bits do not
    remove: a folder that grants others access to new files keeps doing so, and an existing file
    keeps the ACL entries it has.
    """
    # Not O_TRUNC: an existing file is emptied only once it is private, so a file the
    # caller may write but not chmod (another user's) keeps its content.
    flags = os.O_WRONLY | os.O_CREAT | getattr(os, "O_BINARY", 0) | (os.O_EXCL if exclusive else 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        if hasattr(os, "fchmod"):  # an existing file keeps its mode, and the 0600 above went through the umask
            os.fchmod(descriptor, 0o600)
        os.ftruncate(descriptor, 0)
        return os.fdopen(descriptor, "wb")
    except BaseException:
        if exclusive:
            _remove_if_created(path, descriptor)  # the name stays free for the next attempt
        os.close(descriptor)
        raise


def _remove_if_created(path: str | os.PathLike[str], descriptor: int) -> None:
    """Remove the file this call created at `path`, unless another writer has replaced it since.

    The check and the removal are separate steps (POSIX has no conditional unlink), so a
    replacement made between them is narrowed, not ruled out, as in the download writers'
    own cleanup. Only a writer that can rename entries in that folder could make it, and
    such a writer can already replace the download itself.
    """
    try:
        created, current = os.fstat(descriptor), os.lstat(path)
        if (current.st_dev, current.st_ino) == (created.st_dev, created.st_ino):
            os.unlink(path)
    except OSError:
        pass  # the original error is the one to report


def write_private_file(path: Path, content: str) -> None:
    """Replace `path` with a file only its owner can read or write.

    Cookie files hold live logins. The content goes to a new file with mode 0600 and no ACL
    entries, which then replaces `path`: the replacement never follows a symlink at `path`, and
    a file the umask or the folder's inherited ACL had left readable by others becomes private.
    On Linux and macOS the new file is created inside a private staging folder in the same
    directory, so nobody else can open it before it is private: ACL entries are only checked
    when a file is opened. Windows has no mode bits: the file is created next to `path` and gets
    the folder's permissions, as any new file there does.
    """
    _refuse_symlink(path)
    # Resolve the directory once for both files: mkdtemp collapses a `..` after a symlinked
    # directory itself, unlike the kernel does for `path`, and would stage the file elsewhere.
    directory = path.parent.resolve(strict=True)
    staging = Path(tempfile.mkdtemp(dir=directory, prefix=".notte-cookies.")) if os.name == "posix" else None
    try:
        if staging is None:
            fd, name = tempfile.mkstemp(dir=directory, prefix=".notte-cookies.", suffix=".tmp")
            temp = Path(name)
        else:
            _make_private_directory(staging)
            temp = staging / "cookies.json"
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                if hasattr(os, "fchmod"):  # the 0600 above still went through the umask
                    os.fchmod(f.fileno(), 0o600)
                _ = f.write(content)
            os.replace(temp, directory / path.name)
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    finally:
        if staging is not None:
            staging.rmdir()


def _make_private_directory(path: Path) -> None:
    path.chmod(0o700)  # mkdtemp's 0700 went through the umask, which may have dropped search access
    if sys.platform == "darwin":
        # Mode bits do not override macOS ACL entries, and a new folder inherits its parent's
        # inheritable ones (a shared folder granting others read on new files): remove them all,
        # so the file created inside inherits none.
        _ = subprocess.run(["/bin/chmod", "-N", str(path)], check=True, capture_output=True)
