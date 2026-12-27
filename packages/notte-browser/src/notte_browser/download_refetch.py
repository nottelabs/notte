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
Redirects are not followed (the caller refuses 3xx answers). The request carries what the
browser's own request context would: the context's cookies for the URL, the session's extra
HTTP headers and the browser's user agent.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

import httpx

from notte_browser.errors import DownloadDestinationRefusedError

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

# NAT64 prefixes: the well-known one embeds an IPv4 address in its last 32 bits (RFC 6052), the
# local-use one (RFC 8215) is translated by a gateway on the local network.
_NAT64_WELL_KNOWN = ipaddress.IPv6Network("64:ff9b::/96")
_NAT64_LOCAL_USE = ipaddress.IPv6Network("64:ff9b:1::/48")
# IPv4-compatible IPv6 addresses (`::a.b.c.d`, deprecated by RFC 4291): Python counts most of them
# as global, but a dual-stack host can still route them to the embedded IPv4 address.
_IPV4_COMPATIBLE = ipaddress.IPv6Network("::/96")

# Headers this module sets itself; a session's extra HTTP headers never replace them.
_OWN_HEADERS = frozenset({"host", "cookie", "content-length", "transfer-encoding", "connection"})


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
    cookie_header: str | None,
    headers: Mapping[str, str] | None,
    user_agent: str | None,
    timeout_s: float,
) -> RefetchResponse:
    """GET `url` from a public address only, connecting only to addresses that were checked.

    `timeout_s` bounds the whole call: the name lookup, every connection attempt and the body. Each
    connection attempt gets an equal share of what is left for the addresses not tried yet, so an
    address that stalls leaves time to try the next one.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    async with asyncio.timeout_at(deadline):
        destination = await resolve_public_destination(url)

        request_headers: dict[str, str] = {
            name: value for name, value in (headers or {}).items() if name.lower() not in _OWN_HEADERS
        }
        if user_agent and not any(name.lower() == "user-agent" for name in request_headers):
            request_headers["User-Agent"] = user_agent
        host_header = destination.host if ":" not in destination.host else f"[{destination.host}]"
        if destination.port != _default_port(destination.scheme):
            host_header = f"{host_header}:{destination.port}"
        request_headers["Host"] = host_header
        if cookie_header:
            request_headers["Cookie"] = cookie_header

        # TLS is verified against the URL's own host name, sent as SNI, while the socket goes to a checked address.
        extensions = {"sni_hostname": destination.host} if destination.scheme == "https" else {}
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=timeout_s) as client:
            # Like a browser, try the next checked address when one cannot be reached; never one that was not checked.
            for index, address in enumerate(destination.addresses):
                remaining = max(deadline - loop.time(), 0.001)
                connect_s = remaining / (len(destination.addresses) - index)
                request = client.build_request(
                    "GET",
                    _pinned_url(url, destination, address),
                    headers=request_headers,
                    extensions=extensions,
                    timeout=httpx.Timeout(remaining, connect=connect_s),
                )
                try:
                    response = await client.send(request)
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    if index == len(destination.addresses) - 1:
                        raise
                    continue
                body = await response.aread()
                return RefetchResponse(
                    status=response.status_code,
                    headers={name.lower(): value for name, value in response.headers.items()},
                    body=body,
                )
    raise AssertionError("unreachable: resolve_public_destination returns at least one address")
