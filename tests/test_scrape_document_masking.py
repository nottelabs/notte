"""`mask_document`: a vault secret in a scrape's markdown, in every spelling the page or the converter writes it."""

import ast
import time
from pathlib import Path

import pytest
from notte_core.act.privacy import mask_document
from notte_core.credentials.matching import encoded_spellings

CARD = "4111111111111111"  # pragma: allowlist secret
EMAIL = "real_user@example.com"  # pragma: allowlist secret
PASSWORD = "p@ss!w0rd*2(x)&y"  # pragma: allowlist secret
SHORT = "a_b*"  # pragma: allowlist secret
SECRETS = {
    CARD: "4242 4242 4242 4242",
    EMAIL: "user@example.org",
    PASSWORD: "mycoolpassword",  # pragma: allowlist secret
    SHORT: "[short]",
}


@pytest.mark.parametrize(
    "shown",
    [
        PASSWORD,
        CARD,
        EMAIL,
        # markdown escapes, whichever characters a converter escaped
        "real\\_user@example.com",
        "p@ss!w0rd\\*2(x)&y",
        "p@ss\\!w0rd\\*2\\(x\\)\\&y",
        "a\\_b\\*",
        "a\\_b*",
        "a_b\\*",
        # HTML-escaped and URL-quoted in a link, as Python and JavaScript quote it
        "p@ss!w0rd*2(x)&amp;y",
        "real_user%40example.com",
        "p%40ss!w0rd*2(x)%26y",
        "p%40ss%21w0rd%2A2%28x%29%26y",
        # reformatted by the page: groups, full width, zero-width characters, case
        "4111 1111 1111 1111",
        "4111-1111-1111-1111",
        "４１１１ １１１１ １１１１ １１１１",
        "4111\u200b1111\u200b1111\u200b1111",
        "REAL_USER@EXAMPLE.COM",
        # wrapped onto the next line (html2text wraps at 78 characters)
        "4111 1111\n1111 1111",
    ],
)
def test_every_spelling_of_a_secret_is_masked(shown: str) -> None:
    document = f"Review\n\n[profile](/u?e={shown}) and: {shown}.\n"

    masked = mask_document(document, SECRETS)

    assert shown not in masked
    assert masked.startswith("Review\n\n[profile](/u?e=")


@pytest.mark.parametrize(
    "shown",
    [
        # lookalike letters from another script (Cyrillic а, Greek Ε and Χ)
        "re\u0430l_user@ex\u0430mple.com",
        "REAL_USER@\u0395\u03a7AMPLE.COM",
    ],
)
def test_a_secret_shown_with_lookalike_letters_is_masked_whole(shown: str) -> None:
    document = f"Review\n\n[profile](/u?e={shown}) and: {shown}.\n"

    assert mask_document(document, SECRETS) == document.replace(shown, SECRETS[EMAIL])


def test_placeholder_replaces_the_escaped_secret_with_its_backslashes() -> None:
    assert mask_document("Email: real\\_user@example.com\n", SECRETS) == "Email: user@example.org\n"
    assert mask_document("User: a\\_b\\* ok", SECRETS) == "User: [short] ok"


def test_page_text_without_a_secret_is_unchanged() -> None:
    # a reformatted secret is masked only as a whole word (as observe masks it); its exact spelling anywhere
    document = "Order 4111111111111112, ref 4111 1111 1111 11112 for real\\_users and a\\_bc, total $12.30 \\*today\\*"
    assert mask_document(document, SECRETS) == document
    assert mask_document(document, {}) == document


def test_encoded_spellings_cover_javascript_quoting() -> None:
    spellings = encoded_spellings("p@ss!w0rd*2(x) y")
    assert "p%40ss!w0rd*2(x)%20y" in spellings  # encodeURIComponent
    assert "p@ss!w0rd*2(x)%20y" in spellings  # encodeURI
    assert "p%40ss%21w0rd%2A2%28x%29%20y" in spellings  # quote(safe="")
    assert "p%40ss%21w0rd%2A2%28x%29+y" in spellings  # quote_plus
    assert "p@ss!w0rd*2(x) y" not in spellings
    assert "a%7Eb%21c*+d" in encoded_spellings("a~b!c* d")  # URLSearchParams


def _calls(path: Path, names: set[str]) -> list[ast.Call]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and (
            (isinstance(node.func, ast.Name) and node.func.id in names)
            or (isinstance(node.func, ast.Attribute) and node.func.attr in names)
        )
    ]


def test_every_scrape_call_passes_the_vault_secrets() -> None:
    """A new caller of the scrape pipeline must say which vault secrets to mask (`{}` without a vault)."""
    root = Path(__file__).resolve().parents[1] / "packages"
    calls = [
        (path, call)
        for path in root.rglob("*.py")
        if "tests" not in path.parts
        for call in _calls(path, {"scrape_page", "scrape_snapshot"})
    ]
    assert calls
    missing = [f"{path}:{call.lineno}" for path, call in calls if "secrets" not in {kw.arg for kw in call.keywords}]
    assert missing == []


def test_text_shaped_like_a_placeholder_hides_no_secret() -> None:
    masked = mask_document(
        "Token: {{PrivatePass123}}", {"PrivatePass123": "mycoolpassword"}
    )  # pragma: allowlist secret

    assert "PrivatePass123" not in masked
    assert masked == "Token: {{mycoolpassword}}"


def test_overlapping_secrets_are_both_masked() -> None:
    masked = mask_document("id abcdefghijklmn", {"abcdefgh": "[first]", "fghijklmn": "[second]"})

    assert not any(part in masked for part in ("abcdefgh", "fghijklmn", "ijklmn"))
    assert masked.startswith("id ")


@pytest.mark.parametrize("shown", ["Pass%2Fword123", "Pass%2fword123", "Pass/word123"])
def test_a_percent_escape_of_any_letter_case_is_masked(shown: str) -> None:
    masked = mask_document(f"[next](/u?p={shown})", {"Pass/word123": "mycoolpassword"})  # pragma: allowlist secret

    assert masked == "[next](/u?p=mycoolpassword)"


def test_a_placeholder_in_a_link_destination_keeps_the_link() -> None:
    document = 'Order for Jane Roe: [Order](/orders?name=Jane%20Roe "Jane Roe")'

    masked = mask_document(document, {"Jane Roe": "John Doe"})

    assert masked == 'Order for John Doe: [Order](/orders?name=John%20Doe "John Doe")'


@pytest.mark.timing
def test_unclosed_angle_destinations_cost_linear_time() -> None:
    document = "](<a)" * 40_000 + " Jane Roe"

    started = time.perf_counter()
    masked = mask_document(document, {"Jane Roe": "John Doe"})

    assert masked.endswith(" John Doe")
    # quadratic scanning took about 15 s here; linear takes milliseconds
    assert time.perf_counter() - started < 2


@pytest.mark.parametrize("shown", ["alpha%26amp%3Bbeta", "alpha+%26amp%3B+beta"])
def test_a_secret_html_escaped_then_url_quoted_is_masked(shown: str) -> None:
    secret = "alpha&beta" if "+" not in shown else "alpha & beta"  # pragma: allowlist secret
    masked = mask_document(f"[next](/u?p={shown})", {secret: "mycoolpassword"})  # pragma: allowlist secret

    assert masked == "[next](/u?p=mycoolpassword)"


@pytest.mark.parametrize(
    ("document", "expected"),
    [
        ("<https://example.test/u?name=Jane%20Roe>", "<https://example.test/u?name=John%20Doe>"),
        ("[Order](/orders/(archived)?name=Jane%20Roe)", "[Order](/orders/(archived)?name=John%20Doe)"),
        ("[Order](/orders\\)x?name=Jane%20Roe)", "[Order](/orders\\)x?name=John%20Doe)"),
    ],
)
def test_a_placeholder_in_an_autolink_or_a_destination_with_parentheses_keeps_the_link(
    document: str, expected: str
) -> None:
    assert mask_document(document, {"Jane Roe": "John Doe"}) == expected


def test_an_encoded_short_secret_matches_only_exactly_in_observe() -> None:
    from notte_browser.action_space import _mask_shown  # pyright: ignore[reportPrivateUsage]

    secrets = {"12/28": "[expiry]"}
    # the expiry URL-quoted is masked as written; page text that only reads like it, letters included, is not
    assert _mask_shown("/card?exp=12%2F28 and 12%2f28", secrets) == "/card?exp=[expiry] and [expiry]"
    assert _mask_shown("Color: #122F28", secrets) == "Color: #122F28"
