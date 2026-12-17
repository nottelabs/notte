import pytest
from notte_core.types import AddCredentialsRequest, DeleteCredentialsRequest, GetCredentialsRequest, validate_url
from notte_core.url import get_root_domain


def test_get_root_domain_with_https():
    """Test get_root_domain with URLs that already have https:// prefix."""
    assert get_root_domain("https://example.com") == "example.com"
    assert get_root_domain("https://www.example.com") == "example.com"
    assert get_root_domain("https://subdomain.example.com") == "example.com"
    assert get_root_domain("https://example.com/path?query=1") == "example.com"


def test_get_root_domain_with_http():
    """Test get_root_domain with URLs that have http:// prefix."""
    assert get_root_domain("http://example.com") == "example.com"
    assert get_root_domain("http://www.example.com") == "example.com"
    assert get_root_domain("http://subdomain.example.com") == "example.com"


def test_get_root_domain_without_protocol():
    """Test get_root_domain with URLs that don't have a protocol prefix."""
    assert get_root_domain("example.com") == "example.com"
    assert get_root_domain("www.example.com") == "example.com"
    assert get_root_domain("subdomain.example.com") == "example.com"
    assert get_root_domain("example.com/path?query=1") == "example.com"


def test_get_root_domain_with_complex_domains():
    """Test get_root_domain with more complex domain structures."""
    assert get_root_domain("example.co.uk") == "example.co.uk"
    assert get_root_domain("subdomain.example.co.uk") == "example.co.uk"
    assert get_root_domain("example.com:8080") == "example.com"
    assert get_root_domain("example.com:8080/path") == "example.com"


def test_get_root_domain_with_ip_addresses():
    """Test get_root_domain with IP addresses."""
    assert get_root_domain("192.168.1.1") == "192.168.1.1"
    assert get_root_domain("https://192.168.1.1") == "192.168.1.1"
    assert get_root_domain("http://192.168.1.1:8080") == "192.168.1.1"


def test_wrong_urls():
    """Test get_root_domain with wrong URLs."""
    assert get_root_domain("invalid-url") == "invalid-url"
    assert get_root_domain("http://") == ""
    assert get_root_domain("https://") == ""
    assert get_root_domain("http://.com") == ""
    assert get_root_domain("https://invalid-url") == "invalid-url"


def test_get_root_domain_with_subdirectory():
    """Test get_root_domain with URL that includes subdirectories."""
    assert get_root_domain("https://app.neo.space/mail/") == "neo.space"


# Tenants of shared-hosting suffixes on the PSL's private section are separate sites: a credential
# stored for one must not be keyed (and so served) like another tenant's.
SEPARATE_TENANTS = [
    ("https://alice.github.io", "https://bob-attacker.github.io/login"),
    ("https://myapp.vercel.app", "https://evil.vercel.app"),
    ("https://tenant1.netlify.app", "https://tenant2.netlify.app"),
    ("https://app1.herokuapp.com", "https://app2.herokuapp.com"),
]


@pytest.mark.parametrize(("stored", "page"), SEPARATE_TENANTS)
def test_get_root_domain_keeps_shared_hosting_tenants_apart(stored: str, page: str) -> None:
    assert get_root_domain(stored) != get_root_domain(page)


@pytest.mark.parametrize(
    ("url", "domain"),
    [
        ("https://alice.github.io/repo", "alice.github.io"),
        ("https://docs.alice.github.io", "alice.github.io"),
        ("https://myapp.vercel.app", "myapp.vercel.app"),
        ("tenant1.netlify.app", "tenant1.netlify.app"),
        ("http://app1.herokuapp.com:8080/x", "app1.herokuapp.com"),
        # a suffix host itself is its own site, distinct from every tenant
        ("https://github.io", "github.io"),
        ("github.io:443", "github.io"),
    ],
)
def test_get_root_domain_on_private_suffixes(url: str, domain: str) -> None:
    assert get_root_domain(url) == domain


@pytest.mark.parametrize("url", ["http://.github.io", ".github.io", "https://.vercel.app/x"])
def test_get_root_domain_rejects_leading_dot_on_private_suffixes(url: str) -> None:
    assert get_root_domain(url) == ""


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("https://www.example.com", "https://login.example.com"),
        ("http://example.com/login", "https://example.com/login"),
        ("https://accounts.example.co.uk", "https://www.example.co.uk"),
    ],
)
def test_get_root_domain_still_groups_subdomains_and_schemes(first: str, second: str) -> None:
    assert get_root_domain(first) == get_root_domain(second)


@pytest.mark.parametrize(("stored", "page"), SEPARATE_TENANTS)
def test_credential_requests_key_shared_hosting_tenants_apart(stored: str, page: str) -> None:
    assert validate_url(stored) != validate_url(page)
    assert AddCredentialsRequest.from_dict(
        {"url": stored, "username": "alice", "password": "pw"}  # pragma: allowlist secret
    ).url == get_root_domain(stored)
    assert GetCredentialsRequest(url=page).url == get_root_domain(page)
    assert DeleteCredentialsRequest(url=page).url == get_root_domain(page)
