import functools
import re
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import unquote, urlparse

import requests

if TYPE_CHECKING:
    import tldextract


# The public suffix list both SDKs derive credential keys from: the Node SDK's exact tldts version is
# built from the same commit, so the two agree on every rule (tldextract's own snapshot lags the list).
PUBLIC_SUFFIX_LIST = Path(__file__).parent / "data" / "public_suffix_list.dat"


@functools.cache
def _domain_extractor() -> "tldextract.TLDExtract":
    # Imported on first use: tldextract (and its filelock/requests-file deps) is not needed to import notte.
    import tldextract

    # Read from the package (a file: URL), never downloaded, with no cache directory; no fallback to
    # tldextract's snapshot, which would silently disagree with the Node SDK.
    # Its private section keeps tenants of shared hosting suffixes apart: `alice.github.io` and
    # `bob.github.io` are different sites, and a credential stored for one must not match the other.
    return tldextract.TLDExtract(
        cache_dir=None,
        suffix_list_urls=(PUBLIC_SUFFIX_LIST.as_uri(),),
        fallback_to_snapshot=False,
        include_psl_private_domains=True,
    )


def clean_url(url: str) -> str:
    # remove anything after ? i.. ?tfs=CBwQARooEgoyMDI0LTEyLTAzagwIAh
    # remove trailing slash
    # remove https://, http://, www.
    base = url.split("?")[0]
    if base.endswith("/"):
        base = base[:-1]
    base = base.replace("https://", "").replace("http://", "")
    base = base.replace("www.", "")
    return base


def is_valid_url(url: str, check_reachability: bool = True) -> bool:
    """Check if the given URL is valid and points to a website.

    Args:
        url (str): The URL to check.

    Returns:
        bool: True if the URL is valid and reachable, False otherwise.
    """
    try:
        # Parse the URL to ensure it has a valid scheme
        parsed_url = urlparse(url)
        if parsed_url.scheme not in ["http", "https"]:
            return False

        if not check_reachability:
            return True
        # Send a HEAD request to the URL
        response = requests.head(url, allow_redirects=True)
        return response.status_code < 400  # Valid if status code is less than 400
    except requests.RequestException:
        return False


# WHATWG URL parsing: the schemes whose URLs always have a host, and where `\\` is a path separator like `/`
_SPECIAL_SCHEMES = frozenset({"http", "https", "ws", "wss", "ftp", "file"})
_SCHEME = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.\-]*):")
# "host:port" without a scheme ("example.com:8080/path"), which a browser would read as scheme "example.com"
_BARE_HOST_PORT = re.compile(r"^[^:/\\?#]+:\d+(?:[/\\?#]|$)")
# leading and trailing C0 controls and spaces, which browsers strip; tabs and newlines are removed anywhere
_C0_OR_SPACE = "".join(chr(code) for code in range(0x21))
_TAB_OR_NEWLINE = re.compile(r"[\t\n\r]")
# WHATWG "forbidden domain code points": a host holding one of them once percent-decoded is not a host a browser loads
_FORBIDDEN_DOMAIN_CHARS = re.compile(r"[\x00-\x20\x7f#%/:<>?@\[\\\]^|]")


def url_scheme(url: str) -> str | None:
    """The scheme of `url` as a browser parses it, lowercase (`HTTP://`, ` http://`, `ht\\ttp://` are all `http`),
    or None for a URL with no scheme."""
    match = _SCHEME.match(_TAB_OR_NEWLINE.sub("", url.strip(_C0_OR_SPACE)))
    return match.group(1).lower() if match is not None else None


def url_host(url: str) -> str | None:
    """The host of `url` as a browser parses it, lowercase, or None for a URL with no host part (`about:blank`,
    `data:...`, `mailto:...`). A URL without a scheme (`example.com/path`) is read as an `https://` URL.

    For http(s), ws(s), ftp and file URLs, `\\` separates the host like `/` does, so
    `https://evil.com\\@github.com/` is on `evil.com`, not `github.com`. The userinfo before the last `@` of the
    authority and the port are dropped, and percent-escapes in the host are decoded. A host that decodes to a
    character no browser host can hold (`/`, `@`, `:`, ...) is read as an empty host. A scheme-relative URL
    (`//example.com/path`) is on the host after its slashes.
    """
    raw = _TAB_OR_NEWLINE.sub("", url.strip(_C0_OR_SPACE))
    match = _SCHEME.match(raw)
    special = True
    if match is None or _BARE_HOST_PORT.match(raw) is not None:
        # a scheme-relative URL (`//example.com/login`) names its host after the slashes, like an https URL does
        rest = raw.lstrip("/\\") if raw[:2] in ("//", "\\\\", "/\\", "\\/") else raw
    else:
        scheme = match.group(1).lower()
        rest = raw[match.end() :]
        if scheme == "file":
            # `file:///path` has an empty host; only `file://host/...` names one
            rest = rest[2:] if rest[:2] in ("//", "\\\\", "/\\", "\\/") else ""
        elif scheme in _SPECIAL_SCHEMES:
            rest = rest.lstrip("/\\")
        elif rest.startswith("//"):
            special = False
            rest = rest[2:]
        else:
            return None
    authority = re.split(r"[/\\?#]" if special else r"[/?#]", rest, maxsplit=1)[0]
    host = authority.rpartition("@")[2]
    if host.startswith("["):
        host = host[: host.find("]") + 1] if "]" in host else host
    else:
        host = host.partition(":")[0]
    if special and not host.startswith("["):
        host = unquote(host)
        if _FORBIDDEN_DOMAIN_CHARS.search(host) is not None:
            # `https://bank.com%2Fevil.com`: a browser refuses this host; never read it as one of its parts
            return ""
    return host.lower()


def redact_url(url: str) -> str:
    """`url` as an error message or log line may name it: without its query, fragment and userinfo.

    A presigned or signed URL (object storage, a download link, a decrypted function URL) is a bearer credential:
    its signature sits in the query (`X-Amz-Signature=...`, `Signature=...`, `token=...`), and a URL's userinfo is a
    password. Whoever reads an exception or a log line that holds the whole URL can fetch the resource until it
    expires, so errors name the resource through this instead: `https://bucket.s3.amazonaws.com/key?X-Amz-...`
    becomes `https://bucket.s3.amazonaws.com/key`. Tabs and newlines are removed first, as a browser does.

    Everything before the last `@` that precedes the first `/` is treated as userinfo and dropped, even past a `\\`
    (which a browser reads as `/` in an http(s) URL), so a password holding a `\\` is dropped whole.
    Dropping too much only names the resource less exactly (`https://evil.test\\@good.test/x` becomes
    `https://good.test/x`); keeping part of a password would put it in the log.
    """
    raw = _TAB_OR_NEWLINE.sub("", url.strip(_C0_OR_SPACE))
    # Cut at the first `?` or `#` of the raw text: whatever a parser reads as the query or fragment starts after it.
    base = re.split(r"[?#]", raw, maxsplit=1)[0]
    scheme = _SCHEME.match(base)
    head = scheme.group(0) if scheme is not None else ""
    rest = base[len(head) :]
    if head and not rest.startswith(("/", "\\")):
        # No `//` after the "scheme": in `user:pass@host/path` it is the user name, part of the userinfo.
        head, rest = "", base
    after = rest.lstrip("/\\")
    first_slash = after.find("/")
    userinfo_end = after.rfind("@", 0, len(after) if first_slash < 0 else first_slash)
    return head + rest[: len(rest) - len(after)] + after[userinfo_end + 1 :]


# Presigned storage downloads (function code, replay videos) fetch the URL the API returned and nothing else, the
# rule of the Node SDK's and the CLI's: HTTPS, or plain HTTP on a loopback host for local development, no URL
# credentials, and no redirect. Storage serves a presigned object itself, so a redirect means the URL or the answer
# is not what the API meant to hand out.
PRESIGNED_REDIRECT_REFUSAL = "Refusing to follow a redirect from a presigned download URL"
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def presigned_download_refusal(url: str) -> str | None:
    """Why `url` must not be fetched as a presigned download, or `None` when it may be. Never names its query."""
    try:
        parsed = urlparse(url)
        host = parsed.hostname
        _ = parsed.port  # validated only when read
    except ValueError:  # an unclosed IPv6 bracket, an invalid port
        return "Refusing to download from an invalid URL"
    scheme = parsed.scheme.lower()
    if scheme != "https" and not (scheme == "http" and host in _LOOPBACK_HOSTS):
        return f"Refusing to download from an insecure URL: {scheme}://{parsed.netloc.rpartition('@')[2]}"
    if "@" in parsed.netloc:
        return "Refusing to download from a URL containing credentials"
    return None


def redacted_request_error(error: requests.RequestException, url: str) -> requests.RequestException:
    """`error` again, of the same type and with its response, but naming `url` through `redact_url`.

    requests and urllib3 write the URL they fetched, query included, into their messages (`... for url: <url>`,
    `Max retries exceeded with url: <path>?<query>`). Raise this `from None` so the original is not printed either.
    """
    response = error.response
    detail = f"{response.status_code} {response.reason}" if response is not None else type(error).__name__
    return type(error)(f"Failed to download {redact_url(url)}: {detail}", response=response, request=error.request)


def get_root_domain(url: str) -> str:
    """Get the root domain of a URL.

    The registrable domain uses both sections of the public suffix list, so a tenant of a shared
    hosting suffix is its own root domain ("alice.github.io", not "github.io"). A private suffix
    host itself ("https://github.io") is its own root domain. Domains are lowercase, like hostnames.
    A host whose ending is not on the list (".internal", ".corp", ".lan") follows the list's default rule:
    "gitlab.company.internal" is on "company.internal", never on "internal" (`_unlisted_root_domain`).

    The host is read as a browser reads it (`url_host`): `https://evil.com\\@github.com/login` is on
    `evil.com`, so a page there never gets the root domain of `github.com`.

    Args:
        url: The URL to read the domain from.

    Returns:
        The root domain of the URL (e.g., "example.com" from "https://www.example.com/path"),
        or an empty string for malformed URLs that start with a dot.
    """
    from tldextract.remote import lenient_netloc

    host = url_host(url)
    # no host part (`about:blank`, `mailto:...`): read the string as before
    target = url if host is None else _browser_mapped_host(host)
    extracted = _domain_extractor()(target)
    if len(extracted.domain) == 0:
        # A private suffix is also a host of its own (github.io): keep it whole, distinct from its tenants.
        if extracted.is_private and not lenient_netloc(target).startswith("."):
            return extracted.suffix.lower()
        return ""
    if len(extracted.suffix) == 0 and len(extracted.subdomain) > 0:
        return _unlisted_root_domain(extracted.subdomain, extracted.domain, lenient_netloc(target))
    return ".".join((extracted.domain, extracted.suffix)).rstrip(".").lower()


def _browser_mapped_host(host: str) -> str:
    """`host` with the UTS #46 mapping a browser applies before it reads the name (nontransitional, STD3 rules off):
    full-width and other compatibility forms become their plain letters and dots (`alice.github.ｉｏ` is
    `alice.github.io`, `。company.internal` starts with a dot), so the public suffix is chosen from the name the
    browser loads. Non-ASCII letters stay Unicode (`bücher.de`), as stored keys spell them. A mapping that yields a
    character no host can hold (`℀` is `a/c`) leaves no host; a code point UTS #46 disallows leaves `host` as it is."""
    if host.isascii():
        return host
    import idna

    try:
        mapped = idna.uts46_remap(host, std3_rules=False, transitional=False)
    except idna.IDNAError:
        return host
    return "" if _FORBIDDEN_DOMAIN_CHARS.search(mapped) is not None else mapped


# The WHATWG URL standard's "ends in a number": such a host is an IPv4 address in some spelling, or invalid.
_ENDS_IN_A_NUMBER = re.compile(r"[0-9]+|0[xX][0-9a-fA-F]*")


def _unlisted_root_domain(subdomain: str, last_label: str, netloc: str) -> str:
    """The root domain of a dotted host whose ending is not on the public suffix list (`gitlab.company.internal`).

    The list's default rule (`*`) applies, as in the Node SDK (tldts) and the list's own algorithm: the unknown
    last label is the public suffix, so the root domain is the last two labels (`company.internal`). It never
    collapses to the last label alone, which every host under `.internal`, `.corp`, `.lan` or `.local` shares:
    a credential saved for `gitlab.company.internal` must not match `build.other-team.internal`.
    Hosts with no root domain keep their whole name and so match only themselves: single-label names
    (`intranet`, `localhost`) and IP literals never reach here, and a host with an empty label (`a..internal`)
    is returned whole, as is a host whose last label is a number (`10.0.1`): a browser reads that as an IPv4
    address (`10.0.0.1`), never as a name under an ending. A leading dot (`.company.internal`) names no host,
    as for private suffixes. Internationalized labels take the ASCII form a browser gives them
    (`gitlab.bücher.internal` is on `xn--bcher-kva.internal`, the Node SDK's key), so a login saved with either
    spelling matches the page; a label no browser can encode keeps the whole host.
    """
    if netloc.startswith("."):
        return ""
    whole = f"{subdomain}.{last_label}".lower()
    parent = subdomain.rsplit(".", 1)[-1]
    if len(parent) == 0 or _ENDS_IN_A_NUMBER.fullmatch(last_label) is not None:
        return whole
    labels = (_browser_label(parent), _browser_label(last_label))
    if labels[0] is None or labels[1] is None:
        return whole
    return f"{labels[0]}.{labels[1]}"


def _browser_label(label: str) -> str | None:
    """`label` as a browser writes it in a URL's host (the WHATWG URL standard's domain to ASCII): mapped by UTS #46,
    nontransitional, so `ß` stays `ß` and never becomes `ss`, then punycode when it is not ASCII. Underscores and
    symbols such as `❤` are kept, as browsers keep them. None when the label holds a code point UTS #46 disallows."""
    if label.isascii():
        return label.lower()
    import idna

    try:
        mapped = idna.uts46_remap(label, std3_rules=False, transitional=False)
    except idna.IDNAError:
        return None
    return mapped if mapped.isascii() else "xn--" + mapped.encode("punycode").decode("ascii")
