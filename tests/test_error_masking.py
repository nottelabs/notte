"""`mask_error` masks every text an error carries, down its chain, and replaces what it cannot mask."""

import time
from urllib.parse import quote

import pytest
from notte_core.act.privacy import MASKED_TEXT, document_mask
from notte_core.credentials import EMAIL, PASSWORD
from notte_core.errors import ActionExecutionError, FileChooserOpenedError, NotteBaseError, mask_error
from pydantic import TypeAdapter

from tests.browser.test_action_error_secret_masking import PLACEHOLDER, assert_masked, error_texts


def test_mask_error_masks_the_whole_chain_and_replaces_what_it_cannot_mask() -> None:
    secret = "s3cret-value"  # pragma: allowlist secret

    def mask(text: str) -> str:
        return text.replace(secret, PLACEHOLDER)

    try:
        try:
            _ = TypeAdapter(int).validate_python(secret)
        except Exception as cause:
            raise ActionExecutionError("fill", f"https://x.org/?q={secret}", reason="kept nothing") from cause
    except ActionExecutionError as raised:
        error = raised
    masked = mask_error(error, mask)
    assert masked is error
    assert PLACEHOLDER in masked.dev_message
    # the cause pydantic wrote cannot be masked: it is dropped, not kept with the secret
    assert_masked(error_texts(masked), secret)

    try:
        _ = TypeAdapter(int).validate_python(secret)
    except Exception as raised:
        replaced = mask_error(raised, mask)
    assert isinstance(replaced, NotteBaseError)
    assert PLACEHOLDER in str(replaced)
    assert_masked(error_texts(replaced), secret)

    untouched = ValueError("nothing to hide")
    assert mask_error(untouched, mask) is untouched


def test_a_placeholder_holding_its_secret_is_masked_once() -> None:
    """A vault value inside its own placeholder (`password` in `mycoolpassword`) is masked in one pass, and an error
    is masked once: masked again with the same record of masked errors, it is left as it is and keeps its type."""
    mask = document_mask({"password": PASSWORD})
    assert mask("https://x.org/?p=password and password") == f"https://x.org/?p={PASSWORD} and {PASSWORD}"
    masked: set[BaseException] = set()
    error = ActionExecutionError("fill", "https://x.org/?p=password", reason="kept nothing")
    assert mask_error(mask_error(error, mask, masked), mask, masked) is error
    assert error.dev_message == f"Failed to execute action: fill on https://x.org/?p={PASSWORD}. Reason: kept nothing"


def test_a_lower_case_escape_of_a_secret_that_starts_with_its_placeholder_is_masked() -> None:
    mask = document_mask({"mycoolpassword/": PASSWORD})
    assert mask("https://x.org/?p=mycoolpassword%2f") == f"https://x.org/?p={PASSWORD}"
    assert mask("https://x.org/?p=mycoolpassword%2F&q=1") == f"https://x.org/?p={PASSWORD}&q=1"


def test_a_secret_matching_an_error_type_name_keeps_the_type() -> None:
    """A vault value that is a word of an error's type name (`Error`) does not make its clean message look unmasked."""
    mask = document_mask({"Error": PASSWORD})
    error = FileChooserOpenedError()
    assert mask_error(error, mask) is error
    assert isinstance(error, FileChooserOpenedError)


@pytest.mark.parametrize(
    ("secret", "placeholder"),
    [
        ("mycoolpassword-2026!", PASSWORD),
        ("mycoolpassword1", PASSWORD),
        ("testuser@example.org", EMAIL),
        ("a-mycoolpassword", PASSWORD),
    ],
)
def test_a_secret_holding_its_placeholder_is_masked_whole(secret: str, placeholder: str) -> None:
    mask = document_mask({secret: placeholder})
    for text in (f"https://x.org/?p={secret}", f"https://x.org/?p={quote(secret, safe='')}", f"{secret} and {secret}"):
        once = mask(text)
        assert secret not in once and quote(secret, safe="") not in once, once
        assert placeholder in once
        assert mask(once) == once
    error = ActionExecutionError("fill", f"https://x.org/?p={secret}", reason="kept nothing")
    assert mask_error(error, mask) is error
    assert secret not in error.dev_message


@pytest.mark.timing
def test_a_text_repeating_a_placeholder_is_masked_in_linear_time() -> None:
    """A page can repeat a placeholder many times: each occurrence reads only the text around it."""
    mask = document_mask({"mycoolpassword-2026!": PASSWORD, "testuser@example.org": EMAIL})
    text = f"{PASSWORD} " * 20_000 + "mycoolpassword-2026!"
    started = time.perf_counter()
    masked = mask(text)
    assert time.perf_counter() - started < 5
    assert masked == f"{PASSWORD} " * 20_000 + PASSWORD


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("mycoolpassword11", PASSWORD),
        ("https://x.org/?p=mycoolpassword111&q=mycoolpassword1", f"https://x.org/?p={PASSWORD}&q={PASSWORD}"),
    ],
)
def test_masking_never_writes_a_secret_that_extends_its_placeholder(text: str, expected: str) -> None:
    """Masking `mycoolpassword1` in `mycoolpassword11` writes `mycoolpassword` followed by `1`: masked again, once."""
    mask = document_mask({"mycoolpassword1": PASSWORD})
    once = mask(text)
    assert once == expected
    assert mask(once) == once
    error = ActionExecutionError("fill", f"https://x.org/?p={text}", reason="kept nothing")
    assert mask_error(error, mask) is error
    assert error.dev_message == f"Failed to execute action: fill on https://x.org/?p={expected}. Reason: kept nothing"


def test_a_text_that_keeps_rewriting_a_secret_is_hidden_whole() -> None:
    mask = document_mask({"mycoolpassword1": PASSWORD})
    masked = mask("https://x.org/?p=mycoolpassword" + "1" * 40)
    assert masked == MASKED_TEXT
    assert mask(masked) == masked


def test_the_notice_that_replaces_a_text_is_stable_whatever_the_secrets() -> None:
    """A vault value that is a word of the notice (`hidden`) leaves nothing of a text that keeps rewriting a secret."""
    mask = document_mask({"mycoolpassword1": PASSWORD, "hidden": PASSWORD})
    masked = mask("https://x.org/?p=mycoolpassword" + "1" * 40)
    assert masked == ""
    assert mask(masked) == masked


def test_a_placeholder_already_in_a_text_is_kept() -> None:
    """A message written with a placeholder (`Filled ... with mycoolpassword`) is not wrapped by the mask of a secret
    the placeholder holds, while the secret itself is masked."""
    mask = document_mask({"password": PASSWORD})
    assert mask(f"Filled the field with {PASSWORD}") == f"Filled the field with {PASSWORD}"
    assert mask(f"{PASSWORD} then password") == f"{PASSWORD} then {PASSWORD}"
    assert mask(mask("?p=password")) == f"?p={PASSWORD}"


def test_a_secret_equal_to_its_placeholder_changes_nothing() -> None:
    """A holder named as its placeholder: a text with it, also URL-quoted in a link, keeps its diagnostic."""
    mask = document_mask({"John Doe": "John Doe"})
    assert mask("[pay](/?name=John%20Doe) failed") == "[pay](/?name=John%20Doe) failed"


def test_a_secret_inside_its_quoted_placeholder_is_no_leftover() -> None:
    """`Doe` is in its placeholder `John Doe`, which a link holds URL-quoted: masked once, not replaced whole."""
    mask = document_mask({"Doe": "John Doe"})
    masked = mask("[pay](/?name=Doe) failed")
    assert masked == "[pay](/?name=John%20Doe) failed"


def test_a_secret_running_past_a_kept_placeholder_is_masked() -> None:
    mask = document_mask({"password": PASSWORD, "mycoolpassword/": PASSWORD})
    assert mask("https://x.org/?p=mycoolpassword%2f") == f"https://x.org/?p={PASSWORD}"


def test_a_link_around_a_kept_placeholder_stays_one() -> None:
    """A secret masked beside a kept placeholder in a link's destination is URL-quoted like the rest of the link."""
    mask = document_mask({"password": PASSWORD, "Jane Roe": "John Doe"})
    assert mask(f"[pay](/?p={PASSWORD}&name=Jane%20Roe)") == f"[pay](/?p={PASSWORD}&name=John%20Doe)"
    assert mask(f"[pay](/?p={PASSWORD}&name=Jane%20Roe) and password") == (
        f"[pay](/?p={PASSWORD}&name=John%20Doe) and {PASSWORD}"
    )


def test_a_reformatted_secret_does_not_cross_a_kept_placeholder() -> None:
    """`foobar` matches reformatted (`foo bar`), but not across a placeholder kept between its parts."""
    mask = document_mask({"foobar": "cooljohnny1567", "password": PASSWORD})
    assert mask(f"foo {PASSWORD} bar") == f"foo {PASSWORD} bar"
    assert mask("foo bar") == "cooljohnny1567"
