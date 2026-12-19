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


_MALFORMED_PERCENT_ESCAPE = re.compile(r"%(?![0-9A-Fa-f]{2})")


def is_valid_url(url: str, check_reachability: bool = True, timeout: float = 10.0) -> bool:
    """Check if the given URL is valid and points to a website.

    Args:
        url (str): The URL to check.
        check_reachability (bool): Whether to send a HEAD request to verify reachability.
        timeout (float): Request timeout in seconds when checking reachability.

    Returns:
        bool: True if the URL is valid and reachable, False otherwise.
    """
    try:
        # Parse the URL to ensure it has a valid scheme, hostname, and port
        parsed_url = urlparse(url)
        hostname = parsed_url.hostname
        if parsed_url.scheme not in ["http", "https"] or not hostname:
            return False
        if _MALFORMED_PERCENT_ESCAPE.search(hostname):
            return False
        decoded_hostname = unquote(hostname, errors="strict") if "%" in hostname else hostname
        if any(c.isspace() or ord(c) < 0x20 or ord(c) == 0x7F or c in '<>"%\\^|{}`' for c in decoded_hostname):
            return False
        _ = parsed_url.port

        if not check_reachability:
            return True
        # Send a HEAD request to the URL
        response = requests.head(url, allow_redirects=True, timeout=timeout)
        return response.status_code < 400  # Valid if status code is less than 400
    except (requests.RequestException, ValueError):
        return False


def get_root_domain(url: str) -> str:
    """Get the root domain of a URL.

    The registrable domain uses both sections of the public suffix list, so a tenant of a shared
    hosting suffix is its own root domain ("alice.github.io", not "github.io"). A private suffix
    host itself ("https://github.io") is its own root domain. Domains are lowercase, like hostnames.

    Args:
        url: The URL to read the domain from.

    Returns:
        The root domain of the URL (e.g., "example.com" from "https://www.example.com/path"),
        or an empty string for malformed URLs that start with a dot.
    """
    extracted = _domain_extractor()(url)
    if len(extracted.domain) == 0:
        # A private suffix is also a host of its own (github.io): keep it whole, distinct from its tenants.
        from tldextract.remote import lenient_netloc

        if extracted.is_private and not lenient_netloc(url).startswith("."):
            return extracted.suffix.lower()
        return ""
    return ".".join((extracted.domain, extracted.suffix)).rstrip(".").lower()
