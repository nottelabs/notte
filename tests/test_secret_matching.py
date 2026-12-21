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
    ("secrets", "shown", "masked"),
    [
        # the end of one secret is the start of the next: replaced one after the other, `d` of `cdef` stayed visible
        ({"abc": "<A>", "cdef": "<C>", "efgh": "<E>"}, "x abcdefgh y", "x <A> y"),
        ({"abc": "<A>", "cdef": "<C>"}, "abcdef", "<A>"),
        # two occurrences of one secret that overlap
        ({"aaa": "<P>"}, "aaaa", "<P>"),
        # as the page formatted it: `jane4111` ends with the start of the card number shown after it
        ({"jane4111": "<U>", CARD: CARD_PLACEHOLDER}, "jane4111 1111 1111 1111", "<U>"),
    ],
)
def test_overlapping_secrets_are_replaced_together(secrets: dict[str, str], shown: str, masked: str) -> None:
    assert SecretMatcher(secrets).replace(shown, secrets) == masked
    assert ElementState(value=shown, error=shown).masked(secrets) == ElementState(value=masked, error=masked)


@pytest.mark.parametrize(
    ("shown", "masked"),
    [
        # secrets next to each other, a secret inside another one and a repeated secret keep their own placeholders
        ("abc cde abccde", "<A> <C> <A><C>"),
        ("pay 4111 1111 1111 1111 pin 1111 1111", f"pay {CARD_PLACEHOLDER} pin <N> <N>"),
    ],
)
def test_secrets_that_do_not_overlap_keep_their_own_placeholders(shown: str, masked: str) -> None:
    secrets = {"abc": "<A>", "cde": "<C>", CARD: CARD_PLACEHOLDER, "1111": "<N>"}
    assert SecretMatcher(secrets).replace(shown, secrets) == masked
