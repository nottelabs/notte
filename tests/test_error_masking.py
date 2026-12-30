"""`mask_error` masks every text an error carries, down its chain, and replaces what it cannot mask."""

from notte_core.act.privacy import document_mask
from notte_core.credentials import PASSWORD
from notte_core.errors import ActionExecutionError, NotteBaseError, mask_error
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


def test_masking_twice_keeps_a_placeholder_that_holds_its_secret() -> None:
    """A vault value inside its own placeholder (`password` in `mycoolpassword`) is masked once, not again on every
    pass, and an error masked twice keeps its type."""
    mask = document_mask({"password": PASSWORD})
    once = mask("https://x.org/?p=password and password")
    assert once == f"https://x.org/?p={PASSWORD} and {PASSWORD}"
    assert mask(once) == once
    error = ActionExecutionError("fill", "https://x.org/?p=password", reason="kept nothing")
    assert mask_error(mask_error(error, mask), mask) is error
    assert PASSWORD in error.dev_message and "?p=password" not in error.dev_message
