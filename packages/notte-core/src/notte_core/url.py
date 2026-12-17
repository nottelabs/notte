import functools
from typing import TYPE_CHECKING
from urllib.parse import urlparse

import requests

if TYPE_CHECKING:
    import tldextract


@functools.cache
def _domain_extractor() -> "tldextract.TLDExtract":
    # Imported on first use: tldextract (and its filelock/requests-file deps) is not needed to import notte.
    import tldextract

    # The public suffix list snapshot bundled with tldextract: no download on first use and no cache directory.
    # Its private section keeps tenants of shared hosting suffixes apart: `alice.github.io` and
    # `bob.github.io` are different sites, and a credential stored for one must not match the other.
    return tldextract.TLDExtract(cache_dir=None, suffix_list_urls=(), include_psl_private_domains=True)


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


def get_root_domain(url: str) -> str:
    """Get the root domain of a URL.

    The registrable domain uses both sections of the public suffix list, so a tenant of a shared
    hosting suffix is its own root domain ("alice.github.io", not "github.io"). A private suffix
    host itself ("https://github.io") is its own root domain.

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
            return extracted.suffix
        return ""
    extracted = ".".join((extracted.domain, extracted.suffix))
    if extracted[-1] == ".":
        return extracted[:-1]
    return extracted
