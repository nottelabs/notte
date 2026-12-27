"""Re-fetch a download's URL from this process, for a browser that runs elsewhere.

`download_file` fetches a raw file's URL again, and a click download's URL, because a browser
reached over `cdp_url` keeps its downloads on its own host. That request leaves from this
process, not from the browser, and the browser side picks the URL: a CDP client can answer a
navigation itself, so the browser reports a URL it never contacted. From here the same URL can
reach hosts the browser cannot (this machine's loopback, its private network, a cloud metadata
service), and the answer would be stored as a session file.

So for a remote browser the re-fetch goes only to public addresses: the host is resolved once,
every address it resolves to must be public, and the connection is made to the address that was
checked, so a name that resolves differently a moment later (DNS rebinding) cannot move it.
Redirects are not followed (the caller refuses 3xx answers). The caller (`files.refetch_download`)
gives it the headers Playwright's request context would have sent and applies the answer's
`Set-Cookie` headers back to the browser (`parse_set_cookies`), as that request context did.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import socket
import time
from collections.abc import Awaitable, Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

import httpx
from notte_core.url import get_root_domain
from typing_extensions import override

from notte_browser.errors import DownloadDestinationRefusedError

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

# NAT64 prefixes: the well-known one embeds an IPv4 address in its last 32 bits (RFC 6052), the
# local-use one (RFC 8215) is translated by a gateway on the local network.
_NAT64_WELL_KNOWN = ipaddress.IPv6Network("64:ff9b::/96")
_NAT64_LOCAL_USE = ipaddress.IPv6Network("64:ff9b:1::/48")
# IPv4-compatible IPv6 addresses (`::a.b.c.d`, deprecated by RFC 4291): Python counts most of them
# as global, but a dual-stack host can still route them to the embedded IPv4 address.
_IPV4_COMPATIBLE = ipaddress.IPv6Network("::/96")

# Headers this module sets itself or that describe one connection; a caller's headers never carry them.
_OWN_HEADERS = frozenset({"host", "content-length", "transfer-encoding", "connection", "keep-alive", "te", "upgrade"})

# HTTPX logs every request's URL at INFO, and a download URL can carry a credential in its query.
_IN_REFETCH: ContextVar[bool] = ContextVar("notte_download_refetch", default=False)


class _DropRefetchRequestLogs(logging.Filter):
    @override
    def filter(self, record: logging.LogRecord) -> bool:
        return not _IN_REFETCH.get()


_REQUEST_LOG_FILTER = _DropRefetchRequestLogs()
# Filters do not reach a child logger's records, so each logger HTTPX and httpcore write to is named.
for _logger_name in (
    "httpx",
    "httpcore",
    "httpcore.connection",
    "httpcore.http11",
    "httpcore.http2",
    "httpcore.proxy",
    "httpcore.socks",
):
    logging.getLogger(_logger_name).addFilter(_REQUEST_LOG_FILTER)


@contextmanager
def _without_request_logs() -> Iterator[None]:
    token = _IN_REFETCH.set(True)
    try:
        yield
    finally:
        _IN_REFETCH.reset(token)


def _is_public_single(address: IPAddress) -> bool:
    return address.is_global and not (address.is_multicast or address.is_reserved or address.is_unspecified)


def is_public_address(address: IPAddress) -> bool:
    """Whether a connection to `address` can only reach the public internet.

    Refuses loopback, private, shared (CGNAT), link-local (cloud metadata), multicast, reserved and
    documentation ranges. An IPv6 address that stands for an IPv4 one (IPv4-mapped, IPv4-compatible,
    NAT64) is judged by the IPv4 address it embeds, whatever Python's version says of the IPv6 form;
    6to4 and Teredo tunnels, and NAT64's local-use prefix, are refused outright.
    """
    if isinstance(address, ipaddress.IPv4Address):
        return _is_public_single(address)
    if address.scope_id is not None or address in _NAT64_LOCAL_USE:
        return False
    if address.sixtofour is not None or address.teredo is not None:
        return False
    if address.ipv4_mapped is not None:
        return _is_public_single(address.ipv4_mapped)
    if address in _NAT64_WELL_KNOWN or address in _IPV4_COMPATIBLE:
        return _is_public_single(ipaddress.IPv4Address(int(address) & 0xFFFFFFFF))
    return _is_public_single(address)


def is_remote_browser(cdp_url: str | None) -> bool:
    """Whether a browser reached at `cdp_url` may sit on another network than this process.

    A browser this process launched (no `cdp_url`), or one reached on this machine's loopback, shares
    this machine's network: a request from here reaches nothing the browser could not. Any other
    `cdp_url`, or one that does not parse, may not.
    """
    if cdp_url is None:
        return False
    try:
        host = urlsplit(cdp_url).hostname
    except ValueError:
        return True
    if host is None:
        return True
    if host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return True
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return not address.is_loopback


@dataclass(frozen=True)
class PublicDestination:
    """A URL whose host resolved to public addresses only, and the addresses to connect to, in order."""

    scheme: str
    host: str
    port: int
    addresses: tuple[IPAddress, ...]


async def resolve_public_destination(url: str) -> PublicDestination:
    """Resolve `url`'s host and check that every address it resolves to is public."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise DownloadDestinationRefusedError(url, "its URL is malformed") from None
    scheme = parts.scheme.lower()
    host = parts.hostname
    if scheme not in ("http", "https"):
        raise DownloadDestinationRefusedError(url, "only http and https URLs are fetched")
    # A browser-reported URL never holds these; refuse them rather than guess how another parser reads them.
    if host is None or "\\" in url or parts.username is not None or any(ord(char) < 0x21 for char in url):
        raise DownloadDestinationRefusedError(url, "its URL is malformed")
    port = port if port is not None else (443 if scheme == "https" else 80)
    try:
        found = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise DownloadDestinationRefusedError(url, "its host does not resolve") from None
    addresses: list[IPAddress] = []
    for _family, _type, _proto, _name, sockaddr in found:
        address = ipaddress.ip_address(str(sockaddr[0]).split("%", 1)[0])
        if not is_public_address(address):
            raise DownloadDestinationRefusedError(url, "its host is not a public address")
        addresses.append(address)
    if not addresses:
        raise DownloadDestinationRefusedError(url, "its host does not resolve")
    return PublicDestination(scheme=scheme, host=host, port=port, addresses=tuple(addresses))


@dataclass(frozen=True)
class RefetchResponse:
    status: int
    # Lowercase names, as Playwright's `APIResponse.headers` gives them.
    headers: dict[str, str]
    body: bytes
    # Each `Set-Cookie` header of the answer, unparsed.
    set_cookies: tuple[str, ...] = ()


def _pinned_url(url: str, destination: PublicDestination, address: IPAddress) -> str:
    parts = urlsplit(url)
    literal = f"[{address}]" if isinstance(address, ipaddress.IPv6Address) else str(address)
    netloc = literal if destination.port == _default_port(destination.scheme) else f"{literal}:{destination.port}"
    return urlunsplit((destination.scheme, netloc, parts.path or "/", parts.query, ""))


def _default_port(scheme: str) -> int:
    return 443 if scheme == "https" else 80


async def fetch_public(
    url: str,
    *,
    headers: Mapping[str, str],
    timeout_s: float,
    on_set_cookies: Callable[[tuple[str, ...]], Awaitable[None]] | None = None,
) -> RefetchResponse:
    """GET `url` with `headers` from a public address only, connecting only to addresses that were checked.

    `on_set_cookies` gets the answer's `Set-Cookie` headers as soon as its headers arrive, before
    the body is read, as Playwright's request context applies them, so a body cut short keeps them.

    `timeout_s` bounds the whole call: the name lookup, every connection attempt and the body. Each
    address gets an equal share of what is left for the addresses not tried yet to connect, TCP and
    TLS together, so an address that stalls leaves time to try the next one.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    async with asyncio.timeout_at(deadline):
        destination = await resolve_public_destination(url)

        request_headers = {name: value for name, value in headers.items() if name.lower() not in _OWN_HEADERS}
        host_header = destination.host if ":" not in destination.host else f"[{destination.host}]"
        if destination.port != _default_port(destination.scheme):
            host_header = f"{host_header}:{destination.port}"
        request_headers["Host"] = host_header

        # TLS is verified against the URL's own host name, sent as SNI, while the socket goes to a checked address.
        extensions = {"sni_hostname": destination.host} if destination.scheme == "https" else {}
        with _without_request_logs():
            async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=timeout_s) as client:
                # Like a browser, try the next checked address when one cannot be reached; never one that was not checked.
                for index, address in enumerate(destination.addresses):
                    remaining = max(deadline - loop.time(), 0.001)
                    share = remaining / (len(destination.addresses) - index)
                    request = client.build_request(
                        "GET",
                        _pinned_url(url, destination, address),
                        headers=request_headers,
                        extensions=extensions,
                        # HTTPX applies the connect timeout to the TCP connection and to the TLS handshake in turn.
                        timeout=httpx.Timeout(remaining, connect=share / 2),
                    )
                    try:
                        response = await client.send(request, stream=True)
                    except (httpx.ConnectError, httpx.ConnectTimeout):
                        if index == len(destination.addresses) - 1:
                            raise
                        continue
                    try:
                        set_cookies = tuple(response.headers.get_list("set-cookie"))
                        if on_set_cookies is not None and set_cookies:
                            await on_set_cookies(set_cookies)
                        body = await response.aread()
                    finally:
                        await response.aclose()
                    return RefetchResponse(
                        status=response.status_code,
                        headers={name.lower(): value for name, value in response.headers.items()},
                        body=body,
                        set_cookies=set_cookies,
                    )
    raise AssertionError("unreachable: resolve_public_destination returns at least one address")


SameSite = Literal["Strict", "Lax", "None"]
# Playwright's latest cookie expiry (9999-12-31T23:59:59Z), in seconds since the epoch.
_MAX_COOKIE_EXPIRES = 253402300799
_SAME_SITE: dict[str, SameSite] = {"strict": "Strict", "lax": "Lax", "none": "None"}


@dataclass(frozen=True)
class SetCookie:
    """A `Set-Cookie` header the browser would accept from `url`, ready for `BrowserContext.add_cookies`."""

    name: str
    value: str
    # A domain cookie's domain, or None for a host-only cookie of the URL's host.
    domain: str | None
    path: str
    # Seconds since the epoch, or None for a session cookie.
    expires: float | None
    secure: bool
    http_only: bool
    same_site: SameSite | None

    @property
    def deletes(self) -> bool:
        return self.expires is not None and self.expires <= time.time()


def _is_public_suffix(domain: str) -> bool:
    """`com`, `co.uk`, `github.io`: a name under which every child is a site of its own."""
    child = f"x.{domain}"
    return get_root_domain(f"http://{child}/") == child


def parse_set_cookies(url: str, headers: tuple[str, ...]) -> list[SetCookie]:
    """The cookies `headers` set for `url`, as Playwright's request context reads them.

    A cookie whose domain does not match the URL's host, or is a public suffix, is dropped, as a
    browser drops it.
    """
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    # Only the first slash goes: `//exports/report.pdf` keeps `//exports`, as Playwright's request context reads it.
    default_path = "/" + "/".join(parts.path[1:].split("/")[:-1])
    cookies: list[SetCookie] = []
    for header in headers:
        pair, *attributes = header.split(";")
        name, sep, value = pair.partition("=")
        name, value = name.strip(), value.strip()
        if not sep or not name:
            continue
        domain: str | None = None
        path = default_path
        expires: float | None = None
        max_age: float | None = None
        secure = http_only = False
        same_site: SameSite | None = None
        rejected = False
        for attribute in attributes:
            key, _, attribute_value = attribute.partition("=")
            key, attribute_value = key.strip().lower(), attribute_value.strip()
            if key == "domain" and attribute_value:
                domain = attribute_value.lstrip(".").lower()
                if domain != host and not (host.endswith("." + domain) and not _is_public_suffix(domain)):
                    rejected = True
            elif key == "path" and attribute_value.startswith("/"):
                path = attribute_value
            elif key == "max-age":
                try:
                    max_age = float(max(min(int(attribute_value), _MAX_COOKIE_EXPIRES), -1))
                except ValueError:
                    pass
            elif key == "expires":
                try:
                    expires = parsedate_to_datetime(attribute_value).timestamp()
                except (TypeError, ValueError, IndexError, OverflowError):
                    pass
            elif key == "secure":
                secure = True
            elif key == "httponly":
                http_only = True
            elif key == "samesite":
                same_site = _SAME_SITE.get(attribute_value.lower())
        if rejected or (secure and parts.scheme.lower() != "https" and host != "localhost"):
            continue
        if max_age is not None:
            expires = time.time() + max_age if max_age > 0 else 0.0
        if expires is not None:
            # The latest expiry a browser context takes; a later one would refuse the whole cookie.
            expires = min(expires, float(_MAX_COOKIE_EXPIRES))
        cookies.append(SetCookie(name, value, domain, path, expires, secure, http_only, same_site))
    return cookies
