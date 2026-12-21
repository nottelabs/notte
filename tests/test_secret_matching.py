"""`SecretMatcher` finds vault secrets in page text as typed and as the page reformatted them."""

import unicodedata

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
        "4111/1111/1111/1111",
        "4111_1111_1111_1111",
        "4111,1111,1111,1111",
        "4111\u20131111\u20131111\u20131111",
        "4111    1111    1111    1111",
        "\uff14\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11",
        "\uff14\uff11\uff11\uff11 \uff11\uff11\uff11\uff11 \uff11\uff11\uff11\uff11 \uff11\uff11\uff11\uff11",
        "\u0664\u0661\u0661\u0661\u0661\u0661\u0661\u0661\u0661\u0661\u0661\u0661\u0661\u0661\u0661\u0661",
        "4111\u00ad1111\u00ad1111\u00ad1111",
        "4\u03011\u03011\u03011111111111111",
    ],
)
def test_a_formatted_card_number_matches(shown: str) -> None:
    assert SecretMatcher([CARD]).contains_secret(shown)


@pytest.mark.parametrize("invisible", ["\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u200e", "\u202e"])
def test_invisible_characters_between_the_characters_of_a_secret_are_ignored(invisible: str) -> None:
    shown = invisible.join(CARD)
    matcher = SecretMatcher([CARD])
    assert matcher.contains_secret(shown)
    assert matcher.replace(f"card {shown} ok", {CARD: CARD_PLACEHOLDER}) == f"card {CARD_PLACEHOLDER} ok"
    # they do not count as separators either: three visible ones around them still match
    assert matcher.contains_secret((invisible + " - " + invisible).join(["4111", "1111", "1111", "1111"]))


def test_a_card_expiry_matches_with_or_without_its_slash() -> None:
    matcher = SecretMatcher(["12/28"])
    assert matcher.contains_secret("1228")
    assert matcher.contains_secret("12 / 28")
    assert matcher.contains_secret("12-28")
    assert not matcher.contains_secret("12/29")


def test_replace_keeps_the_text_around_a_reformatted_secret() -> None:
    shown = "\uff14\uff11\uff11\uff11\u200b\uff11\uff11\uff11\uff11 1111/1111"
    assert SecretMatcher([CARD]).replace(f"[{shown}]", {CARD: CARD_PLACEHOLDER}) == f"[{CARD_PLACEHOLDER}]"


def test_a_secret_stored_formatted_matches_the_plain_and_reformatted_spellings() -> None:
    matcher = SecretMatcher(["4242 4242 4242 4242"])
    assert matcher.contains_secret("4242424242424242")
    assert matcher.contains_secret("4242-4242-4242-4242")


@pytest.mark.parametrize(
    "shown",
    [
        "4111 1111 1111 1112",
        "411111111111111",
        "\uff14\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff12",
        "public",
        "",
        "4 1 1 1    1 1 1 1",
        # more than three visible separators between two characters
        "4111////1111////1111////1111",
        "4111 then some words 1111 1111 1111",
    ],
)
def test_unrelated_values_do_not_match(shown: str) -> None:
    assert not SecretMatcher([CARD]).contains_secret(shown)


def test_digits_separated_by_words_do_not_match_a_short_secret() -> None:
    assert not SecretMatcher(["1234"]).contains_secret("Order 12 apples, 34 pears")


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


@pytest.mark.parametrize(("secret", "shown"), [("a!b!c", "a ! b ! c"), ("!@#$", "! @ # $"), ("x#y%", "x-#-y-%")])
def test_a_secret_with_few_letters_and_digits_keeps_its_symbols(secret: str, shown: str) -> None:
    matcher = SecretMatcher([secret])
    assert matcher.contains_secret(shown)
    assert matcher.contains_secret(secret)
    assert matcher.replace(f"[{shown}]", {secret: "{{password}}"}) == "[{{password}}]"
    # its symbols are required: other symbols in their place do not match
    assert not matcher.contains_secret(shown.replace("!", "/").replace("#", "/"))


def test_replace_covers_a_combining_mark_after_the_last_character() -> None:
    secrets = {"café": "{{password}}"}
    matcher = SecretMatcher(secrets)
    assert matcher.replace("cafe\u0301!", secrets) == "{{password}}!"
    assert matcher.replace("caf\u00e9!", secrets) == "{{password}}!"


def test_many_occurrences_are_all_replaced() -> None:
    secrets = {"123": "{{cvv}}", CARD: CARD_PLACEHOLDER}
    text = "123 " * 16_384
    matcher = SecretMatcher(secrets)
    assert matcher.contains_secret(text)
    assert matcher.replace(text, secrets) == "{{cvv}} " * 16_384


def test_a_secret_typed_exactly_keeps_its_own_placeholder() -> None:
    # the password's skeleton is the username: the username shown exactly is still the username
    secrets = {"johnsmith": "{{username}}", "john!smith": "{{password}}"}
    matcher = SecretMatcher(secrets)
    assert matcher.replace("johnsmith", secrets) == "{{username}}"
    assert matcher.replace("john!smith", secrets) == "{{password}}"
    state = ElementState(value="johnsmith")
    assert state.masked(secrets).value == "{{username}}"


def test_replace_covers_the_symbols_around_a_formatted_secret() -> None:
    secrets = {"!abcd?": "{{password}}"}
    matcher = SecretMatcher(secrets)
    assert matcher.replace("[!ab cd?]", secrets) == "[{{password}}]"
    assert matcher.replace("[! ab cd ?]", secrets) == "[{{password}}]"
    # where the page dropped them, the letters alone are replaced
    assert matcher.replace("[ab cd]", secrets) == "[{{password}}]"


def test_a_containing_secret_wins_whichever_skeleton_each_uses() -> None:
    # `b@c#d$` keeps its symbols (3 letters), `a!b@c#d$` does not (4 letters): the containing one still wins
    secrets = {"a!b@c#d$": "{{long}}", "b@c#d$": "{{short}}"}
    matcher = SecretMatcher(secrets)
    assert matcher.replace("a!b@c#d$", secrets) == "{{long}}"
    assert matcher.replace("a ! b@c#d$", secrets) == "{{long}}"
    assert matcher.replace("b@c#d$", secrets) == "{{short}}"


def test_overlapping_secrets_are_all_replaced() -> None:
    # the PIN right after the password overlaps another PIN match: both secrets are still replaced
    secrets = {"secret12": "{{password}}", "1212": "{{pin}}"}
    assert SecretMatcher(secrets).replace("secret121212", secrets) == "{{password}}{{pin}}"
    assert SecretMatcher(secrets).replace("secret12 12 12", secrets) == "{{password}} {{pin}}"


@pytest.mark.parametrize(
    ("secret", "shown"),
    [
        ("office123", "o\ufb03ce123"),  # the ffi ligature
        ("o\ufb03ce123", "office123"),
        ("\ud55c\uad6d\uc5b4\uc785\ub2c8\ub2e4", unicodedata.normalize("NFD", "\ud55c\uad6d\uc5b4\uc785\ub2c8\ub2e4")),
        (unicodedata.normalize("NFD", "\ud55c\uad6d\uc5b4\uc785\ub2c8\ub2e4"), "\ud55c\uad6d\uc5b4\uc785\ub2c8\ub2e4"),
    ],
)
def test_characters_that_expand_match_their_expansion(secret: str, shown: str) -> None:
    matcher = SecretMatcher([secret])
    assert matcher.contains_secret(shown)
    assert matcher.replace(f"[{shown}]", {secret: "{{password}}"}) == "[{{password}}]"


def test_a_hangul_secret_does_not_match_other_syllables_with_the_same_initials() -> None:
    # each syllable is compared whole, not by its first letter
    assert not SecretMatcher(["\ud55c\uad6d\uc5b4\uc785"]).contains_secret("\ud558\uace0\uc624\uc774")


@pytest.mark.parametrize(
    ("secrets", "shown", "masked"),
    [
        # the end of one secret is the start of the next: replacing only the widest one left `ab` and `hij` visible
        ({"abc": "<A>", "cdefg": "<C>", "ghij": "<G>"}, "x abcdefghij y", "x <C> y"),
        ({"abc": "<A>", "cdef": "<C>"}, "abcdef", "<C>"),
        # two occurrences of one secret that overlap
        ({"aaa": "<P>"}, "aaaa", "<P>"),
        # as the page formatted it: `jane4111` ends with the start of the card number shown after it
        ({"jane4111": "<U>", CARD: CARD_PLACEHOLDER}, "jane4111 1111 1111 1111", CARD_PLACEHOLDER),
        # a spelling that bridges two occurrences (`111 1`) is wider than each: alone it left `1` and `111` visible
        ({"1111": "<N>"}, "pin 1111 1111", "pin <N>"),
        ({"1111": "<N>"}, "codes 1111-1111.", "codes <N>."),
    ],
)
def test_overlapping_secrets_leave_no_character_visible(secrets: dict[str, str], shown: str, masked: str) -> None:
    assert SecretMatcher(secrets).replace(shown, secrets) == masked
    assert ElementState(value=shown, error=shown).masked(secrets) == ElementState(value=masked, error=masked)


@pytest.mark.parametrize(
    ("shown", "masked"),
    [
        # secrets next to each other, a secret inside another one and secrets apart keep their own placeholders
        ("abc cde abccde", "<A> <C> <A><C>"),
        ("pay 4111 1111 1111 1111 pin 1111", f"pay {CARD_PLACEHOLDER} pin <N>"),
        ("1111 and 1111", "<N> and <N>"),
    ],
)
def test_secrets_that_do_not_overlap_keep_their_own_placeholders(shown: str, masked: str) -> None:
    secrets = {"abc": "<A>", "cde": "<C>", CARD: CARD_PLACEHOLDER, "1111": "<N>"}
    assert SecretMatcher(secrets).replace(shown, secrets) == masked
