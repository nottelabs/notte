import json
from pathlib import Path

import pytest
from notte_core.credentials.base import BaseVault
from notte_core.types import AddCredentialsRequest, DeleteCredentialsRequest, GetCredentialsRequest, validate_url
from notte_core.url import PUBLIC_SUFFIX_LIST, get_root_domain, url_host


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


# Hosts whose ending is not on the public suffix list: each keeps its own last two labels (the list's default
# rule), so unrelated hosts that share only the ending, or a dotted host and the bare ending, never share a key.
SEPARATE_UNLISTED_HOSTS = [
    ("https://gitlab.company.internal", "https://build.other-team.internal/login"),
    ("https://gitlab.company.internal", "https://internal/"),
    ("https://git.acme.corp", "https://wiki.other.corp"),
    ("https://router.lan", "https://nas.lan"),
    ("https://printer.local", "https://camera.local"),
    ("https://a.ns1.svc.cluster.local", "https://a.svc.other.local"),
    ("https://intranet", "https://intranet.company.internal"),
    ("https://localhost", "https://app.localhost.internal"),
]


@pytest.mark.parametrize(("stored", "page"), SEPARATE_UNLISTED_HOSTS)
def test_get_root_domain_keeps_hosts_under_an_unlisted_ending_apart(stored: str, page: str) -> None:
    assert get_root_domain(stored) != get_root_domain(page)
    assert validate_url(stored) != validate_url(page)


@pytest.mark.parametrize(
    "url",
    ["https://gitlab.company.internal", "https://a.b.c.corp", "https://nas.home.lan", "https://x.y.z.notatld"],
)
def test_get_root_domain_never_collapses_to_an_unlisted_ending(url: str) -> None:
    ending = url.rsplit(".", 1)[-1]
    assert get_root_domain(url) != ending
    assert get_root_domain(url).endswith(f".{ending}")


def test_get_root_domain_keeps_a_host_with_an_empty_label_whole() -> None:
    assert get_root_domain("https://a..internal/") == "a..internal"


@pytest.mark.parametrize(("stored", "page"), SEPARATE_TENANTS)
def test_credential_requests_key_shared_hosting_tenants_apart(stored: str, page: str) -> None:
    assert validate_url(stored) != validate_url(page)
    assert AddCredentialsRequest.from_dict(
        {"url": stored, "username": "alice", "password": "pw"}  # pragma: allowlist secret
    ).url == get_root_domain(stored)
    assert GetCredentialsRequest(url=page).url == get_root_domain(page)
    assert DeleteCredentialsRequest(url=page).url == get_root_domain(page)


# Shared with node-sdk/test/vaults.test.ts: both SDKs must derive the same credential key.
CREDENTIAL_KEYS: list[tuple[str, str]] = [
    (url, key)
    for url, key in json.loads(
        (Path(__file__).parents[1] / "data" / "credential_keys.json").read_text(encoding="utf-8")
    )["cases"]
]


@pytest.mark.parametrize(("url", "key"), CREDENTIAL_KEYS)
def test_credential_keys_match_the_node_sdk(url: str, key: str) -> None:
    assert get_root_domain(url) == key


def test_credential_keys_ignore_case_but_keep_tenants_apart() -> None:
    assert get_root_domain("https://Alice.github.io") == get_root_domain("https://alice.github.io")
    assert get_root_domain("https://ALICE.github.io") != get_root_domain("https://bob.github.io")


def test_environment_credentials_use_the_tenant_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_IO_PASSWORD", "suffix-host")  # pragma: allowlist secret
    monkeypatch.setenv("ALICE_GITHUB_IO_PASSWORD", "alice")  # pragma: allowlist secret
    assert BaseVault._credentials_from_env("https://github.io./") == {"password": "suffix-host"}  # pyright: ignore[reportPrivateUsage]  # pragma: allowlist secret
    assert BaseVault._credentials_from_env("https://Alice.GitHub.io/") == {"password": "alice"}  # pyright: ignore[reportPrivateUsage]  # pragma: allowlist secret


def test_environment_credentials_keep_hosts_under_an_unlisted_ending_apart(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTERNAL_PASSWORD", "every-internal-host")  # pragma: allowlist secret
    monkeypatch.setenv("COMPANY_INTERNAL_PASSWORD", "company")  # pragma: allowlist secret
    assert BaseVault._credentials_from_env("https://gitlab.company.internal/") == {"password": "company"}  # pyright: ignore[reportPrivateUsage]  # pragma: allowlist secret
    with pytest.raises(ValueError, match="OTHERTEAM_INTERNAL_PASSWORD"):
        BaseVault._credentials_from_env("https://build.otherteam.internal/")  # pyright: ignore[reportPrivateUsage]


def _rules() -> list[str]:
    lines = PUBLIC_SUFFIX_LIST.read_text(encoding="utf-8").splitlines()
    return [line.split()[0] for line in lines if line.strip() and not line.startswith("//")]


def test_every_rule_of_the_shipped_list_is_applied() -> None:
    """The extractor uses the list notte-core ships, which the Node SDK's pinned tldts is built from.

    node-sdk/test/vaults.test.ts runs the same probe against tldts.
    """
    rules = _rules()
    assert len(rules) > 10_000
    wrong: list[tuple[str, str, str]] = []
    for rule in rules:
        exception = rule.startswith("!")
        suffix = rule[1:] if exception else rule.removeprefix("*.")
        probe = (
            f"notte-probe.{suffix}" if exception else f"notte-probe.{'wild.' if rule.startswith('*.') else ''}{suffix}"
        )
        expected = (suffix if exception else probe).lower()
        if (got := get_root_domain(f"https://{probe}/")) != expected:
            wrong.append((rule, got, expected))
    assert wrong == []


# The host a browser loads the page from, not the one a naive parser sees: `\\` ends the host of http(s) URLs,
# the userinfo before the last `@` is dropped, and `?` / `#` end the authority.
@pytest.mark.parametrize(
    ("url", "host"),
    [
        ("https://evil.com\\@github.com/login", "evil.com"),
        ("https://evil.com\\.github.com/", "evil.com"),
        ("http:\\\\github.com\\login", "github.com"),
        ("https:github.com/login", "github.com"),
        ("https://github.com@evil.com/", "evil.com"),
        ("https://user:pw@github.com/", "github.com"),  # pragma: allowlist secret
        ("https://evil.com?@github.com", "evil.com"),
        ("https://github.com#@evil.com", "github.com"),
        ("HTTPS://GitHub.COM:443/", "github.com"),
        ("https://exa%6dple.com/", "example.com"),
        ("  https://example.com/\n", "example.com"),
        ("https://exa\tmple.com/", "example.com"),
        ("https://[::1]:8080/", "[::1]"),
        ("wss://chat.example.com/socket", "chat.example.com"),
        ("file:///etc/passwd", ""),
        ("file://server.example.com/share", "server.example.com"),
        # a non-special scheme keeps `\\` in the host, as browsers do
        ("chrome-extension://abcdef/popup.html", "abcdef"),
        ("example.com/login", "example.com"),
        ("example.com:8080/path", "example.com"),
        # scheme-relative: the host follows the slashes
        ("//github.com/login", "github.com"),
        ("\\\\github.com\\login", "github.com"),
        ("/login", ""),
        # a host that decodes to a URL delimiter is no host a browser loads
        ("https://bank.com%2Fevil.com", ""),
        ("https://bank.com%40evil.com/", ""),
        ("https://bank.com%3A443/", ""),
        ("https://bank.com%5C.evil.com/", ""),
        ("https://bank%2525.com/", ""),
        ("about:blank", None),
        ("data:text/html,hi", None),
        ("mailto:jane@example.com", None),
    ],
)
def test_url_host_parses_like_a_browser(url: str, host: str | None) -> None:
    assert url_host(url) == host


@pytest.mark.parametrize(
    ("url", "domain"),
    [
        ("https://evil.com\\@github.com/login", "evil.com"),
        ("https://evil.com\\.github.com/", "evil.com"),
        ("https://attacker.github.io\\@alice.github.io/", "attacker.github.io"),
        ("https://github.com@evil.com/login", "evil.com"),
        ("http:\\\\github.com\\login", "github.com"),
    ],
)
def test_get_root_domain_uses_the_host_a_browser_loads(url: str, domain: str) -> None:
    assert get_root_domain(url) == domain


def test_a_scheme_relative_credential_url_keeps_its_key() -> None:
    stored = "//github.com/login"
    assert get_root_domain(stored) == "github.com"
    assert validate_url(stored) == "github.com"
    assert GetCredentialsRequest(url=stored).url == "github.com"


@pytest.mark.parametrize("url", ["https://bank.com%2Fevil.com", "https://bank.com%40evil.com/"])
def test_a_host_decoding_to_a_delimiter_has_no_credential_key(url: str) -> None:
    # not keyed to `bank.com` nor `evil.com`: no page a browser loads has this host
    assert get_root_domain(url) == ""
    with pytest.raises(ValueError):
        _ = validate_url(url)
