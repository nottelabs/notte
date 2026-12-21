"""`SecretMatcher` finds vault secrets in page text as typed and as the page reformatted them."""

import pytest
from notte_core.credentials.matching import SecretMatcher
from notte_core.element_state import ElementState

CARD = "4111111111111111"
CARD_PLACEHOLDER = "[CardNumberPlaceholder]"


@pytest.mark.parametrize(
    "shown",
    [
        CARD,
        "4111 1111 1111 1111",
        "4111-1111-1111-1111",
        "4111.1111.1111.1111",
        "4111 - 1111 - 1111 - 1111",
        "4111\u00a01111\u00a01111\u00a01111",
        "card: 4111 1111 1111 1111 (visa)",
    ],
)
def test_a_formatted_card_number_matches(shown: str) -> None:
    assert SecretMatcher([CARD]).contains_secret(shown)


def test_a_secret_stored_formatted_matches_the_plain_and_reformatted_spellings() -> None:
    matcher = SecretMatcher(["4242 4242 4242 4242"])
    assert matcher.contains_secret("4242424242424242")
    assert matcher.contains_secret("4242-4242-4242-4242")


@pytest.mark.parametrize(
    "shown",
    ["4111 1111 1111 1112", "411111111111111", "4111/1111/1111/1111", "public", "", "4 1 1 1    1 1 1 1"],
)
def test_unrelated_values_do_not_match(shown: str) -> None:
    assert not SecretMatcher([CARD]).contains_secret(shown)


def test_short_secrets_match_only_exactly() -> None:
    # a 3-digit CVV with separators between its digits would match ordinary text too often
    matcher = SecretMatcher(["123"])
    assert matcher.contains_secret("123")
    assert not matcher.contains_secret("1.2.3")
    # dots and dashes inside a short secret are kept
    assert not SecretMatcher(["a.b"]).contains_secret("about")


def test_other_secrets_match_their_formatted_spellings() -> None:
    matcher = SecretMatcher(["+1 415-555-0100", "jane.doe@example.org"])
    assert matcher.contains_secret("+14155550100")
    assert not matcher.contains_secret("+1 415 555 0199")
    assert matcher.contains_secret("jane.doe@example.org")
    assert not matcher.contains_secret("john.doe@example.org")


def test_replace_prefers_the_longest_secret_and_keeps_other_text() -> None:
    secrets = {CARD: CARD_PLACEHOLDER, "1111": "{{pin}}", "": "ignored"}
    matcher = SecretMatcher(secrets)
    assert matcher.replace("pay 4111 1111 1111 1111 now", secrets) == f"pay {CARD_PLACEHOLDER} now"
    assert matcher.replace("pin 1111", secrets) == "pin {{pin}}"
    assert matcher.replace("nothing here", secrets) == "nothing here"


def test_an_empty_matcher_matches_nothing() -> None:
    matcher = SecretMatcher(["", ""])
    assert not matcher
    assert not matcher.contains_secret("anything")
    assert matcher.replace("anything", {}) == "anything"


def test_element_state_masks_a_reformatted_card_number() -> None:
    state = ElementState(value="4111 1111 1111 1111", value_digest=None, error="4111-1111-1111-1111 was declined")
    masked = state.masked({CARD: CARD_PLACEHOLDER})
    assert masked.value == CARD_PLACEHOLDER
    assert masked.error == f"{CARD_PLACEHOLDER} was declined"
    # an unrelated card number is left as it is
    other = ElementState(value="4111 1111 1111 1112")
    assert other.masked({CARD: CARD_PLACEHOLDER}) == other


@pytest.mark.parametrize("secret", ["alpha----omega", "correct....horse", "pass    phrase", "a - - - - b-c-d"])
def test_a_secret_with_a_long_separator_run_matches_itself(secret: str) -> None:
    # the formatted spellings allow at most three separators between two characters; the exact one is always matched
    matcher = SecretMatcher([secret, "1111"])
    assert matcher.contains_secret(f"shown: {secret}")
    assert matcher.replace(f"shown: {secret}", {secret: "{{password}}", "1111": "{{pin}}"}) == "shown: {{password}}"
    state = ElementState(value=secret)
    assert state.masked({secret: "{{password}}"}).value == "{{password}}"


@pytest.mark.parametrize(
    ("cut", "kept"),
    [
        # the page grouped the digits and the 200-character cut fell inside the last group
        ("A" * 182 + "4111 1111 1111 111", "A" * 182),
        ("A" * 186 + "4111-1111-11", "A" * 186),
        # the cut fell right after a separator
        ("A" * 185 + "4111 1111 1111 ", "A" * 185),
        # error messages collapse whitespace; dots are a separator too
        ("x" * 140 + " card 4111.111", "x" * 140 + " card "),
        # three characters of the secret are masked, as for an unformatted cut
        ("x" * 196 + " 41 1", "x" * 196 + " "),
    ],
)
def test_a_formatted_secret_across_the_cut_is_masked(cut: str, kept: str) -> None:
    state = ElementState(value=cut, value_truncated=True, value_digest="d", error=cut, error_truncated=True)
    masked = state.masked({CARD: CARD_PLACEHOLDER})
    assert masked.value == kept + CARD_PLACEHOLDER
    assert masked.error == kept + CARD_PLACEHOLDER
    assert masked.value_digest is None


@pytest.mark.parametrize(
    "cut",
    [
        # fewer than three of its characters: they match ordinary text too often
        "x" * 197 + " 41",
        # not a start of the secret
        "x" * 182 + "4111 1111 1111 112",
    ],
)
def test_a_cut_value_without_a_formatted_secret_start_is_left_as_it_is(cut: str) -> None:
    state = ElementState(value=cut, value_truncated=True)
    assert state.masked({CARD: CARD_PLACEHOLDER}).value == cut


def test_a_short_secret_across_the_cut_only_matches_as_typed() -> None:
    # under four characters, a secret has no formatted spelling: `7 3 7` is ordinary text
    state = ElementState(value="x" * 195 + "7 3 7", value_truncated=True)
    assert state.masked({"737": "[CardCVVPlaceholder]"}).value == "x" * 195 + "7 3 7"
    exact = ElementState(value="x" * 197 + "737", value_truncated=True)
    assert exact.masked({"737": "[CardCVVPlaceholder]"}).value == "x" * 197 + "[CardCVVPlaceholder]"
