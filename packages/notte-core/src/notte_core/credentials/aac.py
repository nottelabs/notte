from __future__ import annotations

import asyncio
import ntpath
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Unpack

from pydantic import BaseModel, ValidationError
from typing_extensions import override

from notte_core.credentials.base import BaseVault, Credential, CredentialsDict, CreditCardDict
from notte_core.logging import logger
from notte_core.resource import SyncResource
from notte_core.url import get_root_domain


def _is_windows() -> bool:
    return sys.platform == "win32"


def _has_directory(path: str) -> bool:
    """Whether `path` names a directory (absolute or relative) rather than being a bare executable name."""
    if _is_windows():
        # a drive (`C:aac`) names a directory too
        return "/" in path or "\\" in path or bool(ntpath.splitdrive(path)[0])
    return "/" in path


def _executable_in(directory: str, name: str) -> str | None:
    """The executable `name` in `directory`; on Windows `.exe` is appended to a name without an extension, as CreateProcess does."""
    if _is_windows() and not os.path.splitext(name)[1]:
        name += ".exe"
    path = os.path.join(directory, name)
    if os.path.isfile(path) and (_is_windows() or os.access(path, os.X_OK)):
        return path
    return None


def _qualified(path: str) -> str | None:
    """`path` with its root and, on Windows, its drive or share; None when it depends on the current directory.

    A Windows path rooted without a drive (`\\bin\\aac.exe`, which Python before 3.13 calls absolute) is pinned
    to the current drive now, so a later change of drive cannot make it name another file. A drive-relative path
    (`C:aac`) depends on that drive's current directory and gets None, like a relative one.
    """
    if not _is_windows():
        return path if os.path.isabs(path) else None
    drive, rest = ntpath.splitdrive(path)
    if drive.startswith(("//", "\\\\")) and not rest:
        # a share root (`\\server\share`) is fully qualified without a trailing separator
        return path
    if not rest.startswith(("/", "\\")):
        return None
    if drive:
        return path
    return ntpath.splitdrive(os.getcwd())[0] + path


def resolve_executable(path: str) -> str | None:
    """Absolute path of the executable to start for `path`, or None when there is none.

    A child process that receives a credential is started by this absolute path, never by a bare name:
    Windows looks a bare name up in the current directory before PATH, so a planted `aac.exe` in the
    working folder would receive the token. A bare name is searched only in PATH's absolute entries
    (`.`, empty and relative entries also mean the current directory); a path the caller gives,
    absolute or relative, is used as given and made absolute once (against the current directory).
    """
    if _has_directory(path):
        full = _qualified(path)
        if full is None:
            if _is_windows() and ntpath.splitdrive(path)[0]:
                # `C:aac`: relative to another drive's current directory
                return None
            # joined, not normalized: collapsing `..` before a symlink would name another file
            full = os.path.join(os.getcwd(), path)
        return _executable_in(os.path.dirname(full), os.path.basename(full))
    for entry in (os.environ.get("PATH") or os.defpath).split(os.pathsep):
        directory = _qualified(entry)
        if directory is None:
            continue
        found = _executable_in(directory, path)
        if found is not None:
            return found
    return None


class _AacError(BaseModel):
    message: str


class _AacCredential(BaseModel):
    username: str | None = None
    password: str | None = None
    totp: str | None = None


class _AacCachedConnection(BaseModel):
    pass


class _AacConnectionCache(BaseModel):
    """`~/.access-protocol/connection_cache_remote_client.json`, where `aac connect` saves paired connections."""

    connections: list[_AacCachedConnection]


class _AacResponse(BaseModel):
    """Output of `aac connect --domain ... --output json` (aac v0.11.0)."""

    success: bool
    credential: _AacCredential | None = None
    error: _AacError | None = None


class AacVault(BaseVault, SyncResource):
    """Vault backed by the Agent Access Protocol (`aac` CLI, https://github.com/bitwarden/agent-access).

    Credentials are requested per domain through an end-to-end encrypted tunnel to the user's
    credential provider (e.g. Bitwarden Password Manager), when a fill action needs them. They are
    never bulk-loaded or persisted.

    The user runs `aac listen` on their machine and shares the pairing token it prints. The first
    credential request pairs with that token; later requests reuse the connection. The vault keeps that
    connection apart from the ones the user's `aac` has cached, and forgets it on `stop()`: a restarted
    vault pairs again with its token (a rendezvous code only pairs once, a PSK token can pair again).

    AAC numeric TOTP values are generated six- or eight-digit codes. Numeric seeds must use an
    `otpauth` URI to distinguish them from those codes; other Base32 seed values remain supported.

        with AacVault(token="ABC-DEF-GHI") as vault, notte.Session(vault=vault) as session:
            session.execute(type="goto", url="https://github.com/login")
            session.execute(type="form_fill", value={"username": notte.USERNAME, "current_password": notte.PASSWORD})
    """

    def __init__(
        self,
        token: str | None = None,
        proxy_url: str = "wss://ap.lesspassword.dev",
        session: str | None = None,
        timeout: int = 120,
        aac_path: str = "aac",
    ):
        """
        Args:
            token: Rendezvous code (ABC-DEF-GHI) or PSK token printed by `aac listen`. Defaults to the
                `AAC_TOKEN` env var. Without a token, a connection cached by `aac` is used.
            proxy_url: WebSocket URL of the aac proxy server.
            session: Hex fingerprint (or unique prefix) of the cached connection to use when no token is
                given. Required when the user's `aac` has cached more than one connection.
            timeout: Seconds to wait for the user's provider to answer a credential request.
            aac_path: Path to the aac CLI binary, or a name searched in PATH's absolute directories
                (never in the current directory). Resolved to an absolute path when the vault starts.
        """
        super().__init__()
        self.token: str | None = token or os.environ.get("AAC_TOKEN")
        self._initial_token: str | None = self.token
        self.proxy_url: str = proxy_url
        self._session: str | None = session
        self._timeout: int = timeout
        self._aac_path: str = aac_path
        # the absolute path `aac` is started by, resolved in start()
        self._aac_executable: str | None = None
        # $HOME for `aac` once this vault pairs with a token, where `aac` keeps its identity and connections
        self._home: str | None = None
        # one `aac` request at a time: concurrent first requests would pair twice with a single-use token
        self._lock: threading.Lock = threading.Lock()
        self._stopped: bool = False

    @override
    def start(self) -> None:
        executable = self._resolve_aac()
        with self._lock:
            self._aac_executable = executable
            self._stopped = False

    def _resolve_aac(self) -> str:
        executable = resolve_executable(self._aac_path)
        if executable is None:
            raise RuntimeError(
                f"'{self._aac_path}' CLI not found (PATH is searched, the current directory is not). "
                + "Install from: https://github.com/bitwarden/agent-access/releases"
            )
        return executable

    @override
    def stop(self) -> None:
        # Cancelling to_thread does not stop its worker. Join the request's critical section before
        # removing its connection files, and reject queued requests that acquire the lock afterward.
        with self._lock:
            self._stopped = True
            if self._home is not None:
                shutil.rmtree(self._home, ignore_errors=True)
                self._home = None
            # the paired connection is gone: a restarted vault pairs again rather than use the user's cached connections
            self.token = self._initial_token

    def _request_credential(self, domain: str) -> _AacCredential | None:
        """Request the credential for `domain` through the tunnel, pairing first if a token is pending."""
        with self._lock:
            if self._stopped:
                raise RuntimeError("AacVault is stopped. Call start() before requesting credentials.")
            return self._request_credential_locked(domain)

    def _request_credential_locked(self, domain: str) -> _AacCredential | None:
        if self._aac_executable is None:
            # a vault used without start()
            self._aac_executable = self._resolve_aac()
        cmd: list[str] = [
            self._aac_executable,
            "connect",
            "--domain",
            domain,
            "--proxy-url",
            self.proxy_url,
            "--output",
            "json",
            "--timeout",
            str(self._timeout),
        ]
        if self.token and self._home is None:
            # pair in a private $HOME: the new connection is the only one cached there, so later requests select it
            self._home = tempfile.mkdtemp(prefix="notte-aac-")
        # `aac` reads the token from AAC_TOKEN, which keeps it out of the process table; an AAC_TOKEN
        # inherited from this process would pair again with a token already used
        env = {name: value for name, value in os.environ.items() if name != "AAC_TOKEN"}
        if self._home is not None:
            env["HOME"] = self._home
        # the token and `--session` are mutually exclusive in `aac connect`
        if self.token:
            env["AAC_TOKEN"] = self.token
        elif self._session and self._home is None:
            cmd.extend(["--session", self._session])

        try:
            # the pairing handshake comes on top of the credential timeout
            result = subprocess.run(  # noqa: S603
                cmd, capture_output=True, text=True, timeout=self._timeout + 30, check=False, env=env
            )
        except subprocess.TimeoutExpired:
            self._forget_token_once_paired(succeeded=False)
            logger.warning(f"[AacVault] Credential request for {domain} timed out")
            return None

        # stdout may hold the credential, so it never goes into a log message
        try:
            response = _AacResponse.model_validate_json(result.stdout)
        except ValidationError:
            response = None
        error = None if response is None else response.error
        self._forget_token_once_paired(succeeded=response is not None and response.success)
        if result.returncode != 0 or response is None or not response.success or response.credential is None:
            message = (
                error.message if error is not None else (result.stderr.strip() or f"exit code {result.returncode}")
            )
            logger.warning(f"[AacVault] Credential request failed for {domain}: {message}")
            return None
        return response.credential

    def _forget_token_once_paired(self, succeeded: bool) -> None:
        """Drop the token once it paired: a rendezvous code only works once, and later requests use the connection."""
        if self.token is None or self._home is None:
            return
        if not succeeded:
            # `aac` saves the connection as soon as pairing succeeds, even if the credential request then
            # fails (timed out, denied, not found): the vault's private home holds no other connection
            cache = Path(self._home) / ".access-protocol" / "connection_cache_remote_client.json"
            try:
                succeeded = (
                    len(_AacConnectionCache.model_validate_json(cache.read_text(encoding="utf-8")).connections) > 0
                )
            except (OSError, ValidationError):
                return
        if succeeded:
            self.token = None

    @override
    async def _get_credentials_impl(self, url: str) -> CredentialsDict | None:
        domain = get_root_domain(url)
        if not domain:
            return None

        cred = await asyncio.to_thread(self._request_credential, domain)
        if cred is None or not cred.password:
            return None

        result: CredentialsDict = {"password": cred.password}
        if cred.username:
            result["username"] = cred.username
        if cred.totp:
            # AAC can return a generated code; preserve its source when the base vault resolves MFA.
            result["mfa_secret"] = cred.totp
        return result

    @override
    def _mfa_code(self, value: str) -> str:
        if value.isascii() and value.isdecimal():
            if len(value) not in (6, 8):
                raise ValueError("Numeric MFA values must be 6/8-digit codes; provide numeric seeds in an otpauth URI")
            return value
        return super()._mfa_code(value)

    @override
    async def _add_credentials(self, url: str, creds: CredentialsDict) -> None:
        raise NotImplementedError("aac is read-only — manage credentials in your vault app")

    @override
    async def delete_credentials_async(self, url: str) -> None:
        raise NotImplementedError("aac is read-only — manage credentials in your vault app")

    @override
    async def list_credentials_async(self) -> list[Credential]:
        return []

    @override
    async def has_credential_async(self, url: str) -> bool:
        """Query AAC for this domain; the provider does not support listing its credentials."""
        return await self._get_credentials_impl(url) is not None

    @override
    async def set_credit_card_async(self, **kwargs: Unpack[CreditCardDict]) -> None:
        raise NotImplementedError("Credit card not supported via aac")

    @override
    async def get_credit_card_async(self) -> CreditCardDict:
        raise NotImplementedError("Credit card not supported via aac")

    @override
    async def delete_credit_card_async(self) -> None:
        raise NotImplementedError("Credit card not supported via aac")
