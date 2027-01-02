"""`SecretMatcher` finds vault secrets in page text as typed and as the page reformatted them."""

import math
import unicodedata

import pytest
from notte_core.credentials.matching import MAX_SPLIT_PATHS, MAX_SPLIT_STEPS, SecretMatcher, formatted_keeps_symbols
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


# Unicode's default-ignorable code points (`Default_Ignorable_Code_Point` in DerivedCoreProperties.txt), the first
# and last of each range, and control characters: they render as nothing (the Hangul fillers as blank space),
# whatever their general category: a letter (`Lo`), a mark, a format character or a code point not yet assigned
DEFAULT_IGNORABLE = [
    "\u00ad",
    "\u034f",
    "\u061c",
    "\u115f",
    "\u1160",
    "\u17b4",
    "\u17b5",
    "\u180b",
    "\u180e",
    "\u180f",
    "\u200b",
    "\u200f",
    "\u202a",
    "\u202e",
    "\u2060",
    "\u2064",
    "\u2065",
    "\u2066",
    "\u206f",
    "\u3164",
    "\ufe00",
    "\ufe0f",
    "\ufeff",
    "\uffa0",
    "\ufff0",
    "\ufff8",
    "\U0001bca0",
    "\U0001bca3",
    "\U0001d173",
    "\U0001d17a",
    "\U000e0000",
    "\U000e0001",
    "\U000e0002",
    "\U000e001f",
    "\U000e0020",
    "\U000e007f",
    "\U000e0080",
    "\U000e00ff",
    "\U000e0100",
    "\U000e01ef",
    "\U000e01f0",
    "\U000e0fff",
    # control characters other than whitespace (C0, DEL, C1)
    "\x01",
    "\x1b",
    "\x7f",
    "\x9b",
]
FILLED = "QuokkaLantern7342"


@pytest.mark.parametrize("invisible", DEFAULT_IGNORABLE, ids=lambda char: f"U+{ord(char):04X}")
def test_default_ignorable_characters_in_a_secret_are_ignored(invisible: str) -> None:
    """A character that renders as nothing is no character of the secret, whatever its Unicode category: the Hangul
    fillers are letters, the variation selectors marks, the tags format characters, some not even assigned yet."""
    matcher = SecretMatcher([FILLED])
    replacements = {FILLED: "[SecretPlaceholder]"}
    for shown in (
        invisible.join(FILLED),
        invisible.join(["Quokka", "Lantern", "7342"]),
        (invisible * 5).join(["Quokka", "Lantern", "7342"]),
        (invisible + " - " + invisible).join(["Quokka", "Lantern", "7342"]),
    ):
        assert matcher.contains_secret(shown)
        assert matcher.replace(f"value: {shown} end", replacements) == "value: [SecretPlaceholder] end"
    # a secret short enough to keep its symbols in its skeleton (an invisible character is no symbol either)
    short = SecretMatcher(["ab!@"])
    assert short.contains_secret(invisible.join("ab!@"))
    assert short.replace(f"pw {invisible.join('ab!@')}.", {"ab!@": "[pw]"}) == "pw [pw]."


@pytest.mark.parametrize("invisible", DEFAULT_IGNORABLE, ids=lambda char: f"U+{ord(char):04X}")
def test_a_default_ignorable_character_next_to_a_secret_the_page_shows_is_no_letter(invisible: str) -> None:
    """Text the page shows on its own is masked as a whole word: an invisible character before or after the secret
    is no letter that would make it part of a longer word, and neither is it at the edge of a field holding part of
    a split secret."""
    matcher = SecretMatcher([FILLED])
    replacements = {FILLED: "[SecretPlaceholder]"}
    for shown in (FILLED, "Quokka Lantern 7342"):
        masked = matcher.replace_shown(f"Hello {invisible}{shown}{invisible} there", replacements)
        # (a combining mark after the secret belongs to its last character, and is masked with it)
        assert masked.startswith(f"Hello {invisible}[SecretPlaceholder]")
        assert masked.endswith(" there")
        assert "Quokka" not in masked and "7342" not in masked
    card = SecretMatcher([CARD])
    assert all(card.split_spans([f"{invisible}4111", "1111", "1111", f"1111{invisible}"]))
    spans = card.split_spans(["4111", "1111", "x", f"{invisible}1111", f"1111{invisible}"])
    assert [bool(found) for found in spans] == [True, True, False, True, True]


def test_a_blank_braille_pattern_is_a_space() -> None:
    """U+2800 BRAILLE PATTERN BLANK renders as blank space: a separator, a run of them counting once, and no letter
    next to a secret."""
    blank = "\u2800"
    matcher = SecretMatcher([FILLED])
    replacements = {FILLED: "[SecretPlaceholder]"}
    for shown in (blank.join(FILLED), (blank * 5).join(["Quokka", "Lantern", "7342"])):
        assert matcher.contains_secret(shown)
        assert matcher.replace(f"value: {shown} end", replacements) == "value: [SecretPlaceholder] end"
    assert SecretMatcher(["ab!@"]).contains_secret(blank.join("ab!@"))
    assert matcher.replace_shown(f"Hi{blank}{FILLED}{blank}x", replacements) == f"Hi{blank}[SecretPlaceholder]{blank}x"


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


def test_a_separator_between_two_replaced_secrets_is_not_read_as_a_secret() -> None:
    # `de/12` is the formatted `de12`, for which `/` is a separator: with `abcde` and `123456` replaced, only that
    # separator is left between them, and it is no reason to replace all three as one
    secrets = {"abcde": "<A>", "de12": "<D>", "123456": "<N>"}
    assert SecretMatcher(secrets).replace("abcde/123456", secrets) == "<A>/<N>"
    # still a separator when the secret also starts with `/`: its own symbols count only where they matched
    leading = {"abcde": "<A>", "/de12": "<D>", "123456": "<N>"}
    assert SecretMatcher(leading).replace("abcde/123456", leading) == "<A>/<N>"
    # a symbol the secret holds itself, typed exactly, is part of it: `.` and `-` too, full-width ones as well
    for symbol in "@.-\uff0e\uff0d":
        held = {"abcde": "<A>", f"de{symbol}12": "<D>", "123456": "<N>"}
        assert SecretMatcher(held).replace(f"abcde{symbol}123456", held) == "<N>"
    # as are the secret's own leading and trailing symbols around its formatted spelling: `?` of `!abcd?` (the `!`
    # before `x` is not part of it, `x` is between them)
    own = {"xabcd": "<X>", "!abcd?": "<B>"}
    assert SecretMatcher(own).replace("!xabcd?", own) == "!<X>"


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


@pytest.mark.parametrize("cut", ["A" * 182 + "4111 1111 1111 111", "A" * 185 + "411111111111111"])
def test_a_secret_inside_a_cut_start_does_not_break_it_up(cut: str) -> None:
    # replacing the pin inside the card number's groups first would leave the card's other digits visible
    secrets = {CARD: CARD_PLACEHOLDER, "1111": "{{pin}}"}
    state = ElementState(value=cut, value_truncated=True, error=cut, error_truncated=True)
    masked = state.masked(secrets)
    kept = cut[: cut.index("4")]
    assert masked.value == kept + CARD_PLACEHOLDER and masked.error == kept + CARD_PLACEHOLDER


def test_the_longest_cut_start_over_all_secrets_is_masked() -> None:
    # the email's start `1.1.1` also ends the cut card number: the card's longer start is the one masked
    secrets = {"1.1.1@example.org": "{{email}}", CARD: CARD_PLACEHOLDER}
    state = ElementState(value="x" * 185 + "411111111111111", value_truncated=True)
    assert state.masked(secrets).value == "x" * 185 + CARD_PLACEHOLDER


def test_a_whole_secret_running_into_a_cut_start_is_masked_with_it() -> None:
    # the code `abc4111` ends with the start of the card number cut after it: the masked end starts at the code,
    # so no part of the code is left visible
    secrets = {"abc4111": "{{code}}", CARD: CARD_PLACEHOLDER}
    state = ElementState(value="x" * 186 + "abc4111 1111", value_truncated=True)
    assert state.masked(secrets).value == "x" * 186 + CARD_PLACEHOLDER
    # a secret before the cut start stays masked on its own
    before = ElementState(value="x" * 180 + "abc4111 then 4111 11", value_truncated=True)
    assert before.masked(secrets).value == "x" * 180 + "{{code}} then " + CARD_PLACEHOLDER


@pytest.mark.parametrize(
    ("cut", "kept"),
    [
        # every spelling `SecretMatcher` matches: other separators, full-width digits, invisible characters
        ("A" * 182 + "4111/1111/1111/111", "A" * 182),
        ("A" * 182 + "４１１１ １１１１ １１１１ １１１", "A" * 182),
        ("A" * 180 + "4111\u200b1111\u200b1111\u200b111", "A" * 180),
        ("A" * 180 + "4111 \u200b 1111 - 1111 1", "A" * 180),
    ],
)
def test_every_formatted_spelling_of_a_secret_across_the_cut_is_masked(cut: str, kept: str) -> None:
    state = ElementState(value=cut, value_truncated=True)
    assert state.masked({CARD: CARD_PLACEHOLDER}).value == kept + CARD_PLACEHOLDER


def test_a_cut_start_keeps_the_leading_symbols_of_the_secret() -> None:
    secrets = {"!pass-word-2024": "{{password}}"}
    state = ElementState(value="x" * 190 + " !pass word", value_truncated=True)
    assert state.masked(secrets).value == "x" * 190 + " {{password}}"


def test_a_cut_start_that_overlaps_whole_secrets_leaves_none_of_them_visible() -> None:
    # `abc` and `cdef` are whole, `efg` is the start of `efghij` the cut ends in: replacing the whole ones first
    # erased the start of the cut one, and choosing between overlapping ones left `ab` or `g` visible
    secrets = {"abc": "<A>", "cdef": "<C>", "efghij": "<E>"}
    cut = "x" * 193 + "abcdefg"
    state = ElementState(value=cut, value_truncated=True, error=cut, error_truncated=True)
    masked = state.masked(secrets)
    assert masked.value == "x" * 193 + "<E>" and masked.error == "x" * 193 + "<E>"
    # the same chain with the cut secret as long as the whole ones
    chain = {"abc": "<A>", "cdef": "<C>", "efgh": "<E>"}
    assert ElementState(value=cut, value_truncated=True).masked(chain).value == "x" * 193 + "<E>"


def test_a_whole_secret_at_the_cut_keeps_its_own_placeholder() -> None:
    # `johnsmith` is the username, whole, and also the formatted start of the password `john!smith`
    secrets = {"johnsmith": "{{username}}", "john!smith": "{{password}}"}
    for end in ("", " ", " - ", ".\u200b", "/"):
        cut = "x" * (191 - len(end)) + "johnsmith" + end
        state = ElementState(value=cut, value_truncated=True, error=cut, error_truncated=True)
        masked = state.masked(secrets)
        # separators after it are not part of a secret: they stay
        expected = "x" * (191 - len(end)) + "{{username}}" + end
        assert masked.value == expected and masked.error == expected
    # a start of both, with no whole secret at the end: the longer secret's placeholder, as before
    longer = ElementState(value="x" * 190 + "john smi", value_truncated=True)
    assert longer.masked(secrets).value == "x" * 190 + "{{password}}"


def test_a_literal_secret_start_after_a_whole_secret_stays_masked() -> None:
    # `---` is not a separator after the username here: it is the start of the password, typed as it is
    secrets = {"alice": "{{username}}", "---password": "{{password}}"}
    cut = "x" * 192 + "alice---"
    state = ElementState(value=cut, value_truncated=True, error=cut, error_truncated=True)
    masked = state.masked(secrets)
    expected = "x" * 192 + "{{username}}{{password}}"
    assert masked.value == expected and masked.error == expected


def test_an_exact_secret_start_is_kept_when_its_formatted_start_is_a_whole_secret() -> None:
    # `alice///` is a formatted start of the password and the username plus separators; `///` is its exact start
    secrets = {"alice": "{{username}}", "///alice///password": "{{password}}"}
    cut = "x" * 192 + "alice///"
    state = ElementState(value=cut, value_truncated=True, error=cut, error_truncated=True)
    masked = state.masked(secrets)
    expected = "x" * 192 + "{{username}}{{password}}"
    assert masked.value == expected and masked.error == expected


def test_whole_secrets_side_by_side_at_the_cut_keep_their_own_placeholders() -> None:
    # `alice123456` is the start of the longer secret, but the username and the PIN already cover all of it
    secrets = {"alice": "[U]", "123456": "[P]", "alice123456789": "[W]"}
    cut = "x" * 189 + "alice123456"
    state = ElementState(value=cut, value_truncated=True, error=cut, error_truncated=True)
    masked = state.masked(secrets)
    assert masked.value == "x" * 189 + "[U][P]" and masked.error == "x" * 189 + "[U][P]"
    # a start with characters no whole secret covers is still the longer secret's
    partly = ElementState(value="x" * 190 + "alice12345", value_truncated=True)
    assert partly.masked(secrets).value == "x" * 190 + "[W]"


def test_a_secret_s_own_leading_symbol_at_the_cut_stays_masked() -> None:
    # `-abcd 1` is the formatted start of `-abcd12`: its `-` is the secret's own, even though `abcd` and `1` are
    # whole secrets and `-` is a separator elsewhere
    secrets = {"-abcd12": "<S>", "abcd": "<A>", "1": "<O>"}
    cut = "x" * 192 + " -abcd 1"
    state = ElementState(value=cut, value_truncated=True, error=cut, error_truncated=True)
    masked = state.masked(secrets)
    assert masked.value == "x" * 192 + " <S>" and masked.error == "x" * 192 + " <S>"


def test_a_secret_s_own_trailing_symbols_at_the_cut_stay_masked() -> None:
    # `ab cd?` is the formatted `abcd` and the start of its own trailing `??`: the `?` is the secret's
    secrets = {"abcd??": "<X>"}
    for cut, kept in (("x" * 194 + "ab cd?", "x" * 194), ("x" * 192 + "ab cd??", "x" * 192)):
        state = ElementState(value=cut, value_truncated=True, error=cut, error_truncated=True)
        masked = state.masked(secrets)
        assert masked.value == kept + "<X>" and masked.error == kept + "<X>"
    # before all of the secret, the same symbol is ordinary punctuation: `?` after `alice` is not `aliceX??`'s
    others = {"alice": "<U>", "aliceX??": "<P>"}
    cut = "x" * 194 + "alice?"
    state = ElementState(value=cut, value_truncated=True, error=cut, error_truncated=True)
    masked = state.masked(others)
    assert masked.value == "x" * 194 + "<U>?" and masked.error == "x" * 194 + "<U>?"
    # all of the secret, counted as normalized: the ligature `ﬃ` is its three letters `ffi`
    ligature = ElementState(value="x" * 195 + "o\ufb03ce?", value_truncated=True)
    assert ligature.masked({"office??": "<X>"}).value == "x" * 195 + "<X>"
    # a start from inside the ligature matches only `fice` of `ficeX??`: the `?` is not its own
    split = {"office": "<U>", "ficeX??": "<P>"}
    cut = "x" * 195 + "o\ufb03ce?"
    state = ElementState(value=cut, value_truncated=True, error=cut, error_truncated=True)
    masked = state.masked(split)
    assert masked.value == "x" * 195 + "<U>?" and masked.error == "x" * 195 + "<U>?"


MFA = "482913"


def test_a_secret_typed_one_character_per_field_is_found_in_every_field() -> None:
    matcher = SecretMatcher([MFA])
    values = list(MFA)
    assert not any(matcher.contains_secret(value) for value in values)
    assert matcher.split_spans(values) == [[(0, 1, MFA)] for _ in values]
    assert matcher.split_indices(values) == set(range(len(values)))


@pytest.mark.parametrize(
    ("secret", "values"),
    [
        (CARD, ["4111", "1111", "1111", "1111"]),
        (CARD, ["4111 ", "1111 ", "1111 ", "1111"]),
        ("12/28", ["12", "28"]),
    ],
)
def test_a_secret_in_grouped_fields_is_found_in_each_group(secret: str, values: list[str]) -> None:
    matcher = SecretMatcher([secret])
    assert matcher.split_indices(values) == set(range(len(values)))


def test_only_the_fields_holding_a_part_of_a_split_secret_are_found() -> None:
    matcher = SecretMatcher([CARD, MFA])
    # a name before the card's four boxes, the expiry and CVV after them, an empty field in between
    values = ["Jane Doe", "4111", "", "1111", "1111", "1111", "12", "28", "123"]
    assert matcher.split_indices(values) == {1, 3, 4, 5}
    spans = matcher.split_spans(values)
    assert spans[1] == [(0, 4, CARD)] and spans[5] == [(0, 4, CARD)]


def test_a_match_ending_inside_a_word_does_not_hide_the_split_secret() -> None:
    card = "4242424242424242"
    # `42` of the apartment number and the boxes' digits also spell the card number, ending inside the last box
    values = ["Apt 42", "4242", "4242", "4242", "4242"]
    assert SecretMatcher([card]).split_indices(values) == {1, 2, 3, 4}


@pytest.mark.parametrize(
    ("secrets", "values", "holding"),
    [
        # a text field, a checked checkbox's default value and a slider's value between two boxes of the code
        ([MFA], ["4", "8", "x", "2", "9", "1", "3"], {0, 1, 3, 4, 5, 6}),
        ([MFA], ["4", "8", "on", "2", "9", "1", "3"], {0, 1, 3, 4, 5, 6}),
        ([MFA], ["4", "8", "2", "5", "9", "1", "3"], {0, 1, 2, 4, 5, 6}),
        # several fields between the boxes, and before the first one
        ([MFA], ["Jane", "4", "note", "8", "2", "a", "b", "9", "1", "3"], {1, 3, 4, 7, 8, 9}),
        # a field holding a digit of the code itself: both fields that can be that part of the code are masked
        ([MFA], ["4", "8", "2", "2", "9", "1", "3"], set(range(7))),
        # the card's boxes with the code's boxes, and a checkbox, between them
        (
            [MFA, CARD],
            ["4", "8", "on", "2", "9", "1", "3", "4111", "on", "1111", "1111", "1111"],
            {0, 1, 3, 4, 5, 6, 7, 9, 10, 11},
        ),
        # a field ending with the start of the card number, a field between its parts
        ([CARD], ["card 4111 1111", "Jane", "1111 1111"], {0, 2}),
        # a field holding separators only, more than a formatted spelling allows between two characters
        ([MFA], ["4", "8", "--------", "2", "9", "1", "3"], {0, 1, 3, 4, 5, 6}),
    ],
)
def test_a_field_between_the_parts_of_a_split_secret_does_not_hide_it(
    secrets: list[str], values: list[str], holding: set[int]
) -> None:
    assert SecretMatcher(secrets).split_indices(values) == holding


def test_a_split_secret_read_in_too_many_ways_masks_every_field_it_can_be_read_in() -> None:
    # the card's start, then more boxes of `1` than its fifteen other digits: far more ways than the limit to read it
    values = ["4", *["1"] * 20, "Jane"]
    matcher = SecretMatcher([CARD])
    assert math.comb(20, 15) > MAX_SPLIT_PATHS
    spans = matcher.split_spans(values)
    assert spans[:21] == [[(0, 1, CARD)]] * 21 and spans[21] == []


def test_a_split_secret_too_long_to_look_for_masks_every_field_it_can_be_read_in() -> None:
    # thousands of fields holding the code's first digit: each is a start to look on from, past all the others,
    # far more steps than the limit before more than a handful of ways are found
    values = ["4"] * 3000 + list(MFA[1:]) + ["Jane"]
    assert len(values) ** 2 > MAX_SPLIT_STEPS
    assert SecretMatcher([MFA]).split_indices(values) == set(range(len(values) - 1))


def test_a_long_secret_typed_one_character_per_field_is_found() -> None:
    # a path as long as the secret: reading it holds no frame per character
    secret = "ab" * 700
    values = list(secret)
    assert SecretMatcher([secret]).split_indices(values) == set(range(len(values)))


def test_the_limit_fallback_keeps_the_word_edges() -> None:
    # every reading of the expiry ends inside `8202`: too many of them, but none a match
    values = ["Apt 1", *["2"] * 12, "8202"]
    assert SecretMatcher(["12/28"]).split_indices(values) == set()
    # the edges are read in the value itself: `⒈` normalizes to `1.` but is a digit there
    assert SecretMatcher(["12/28"]).split_indices(["⒈1", *["2"] * 12, "8"]) == set()


def test_a_split_secret_after_a_character_normalized_into_letters_is_found() -> None:
    # `㌀` normalizes to letters but is none in the value: the code starts a word after it
    assert SecretMatcher(["12/28"]).split_indices(["㌀1", "x", "228"]) == {0, 2}


@pytest.mark.parametrize("between", [[], ["x"]])
def test_a_split_secret_at_the_cut_end_keeps_the_start_of_the_cut_secret_masked(between: list[str]) -> None:
    from notte_core.element_state import mask_states

    code = "111122"
    secrets = {CARD: "[Card]", code: "[Mfa]"}
    # the browser cut the first value inside the card number: its last group also reads as the code's first digits
    values = ["x" * 190 + " 4111 1111", *between, "22"]
    states = {f"I{i + 1}": ElementState(value=value, value_truncated=i == 0) for i, value in enumerate(values)}
    masked = [state.value or "" for state in mask_states(states, secrets).values()]
    assert masked[0] == "x" * 190 + " [Card]"
    assert masked[-1] == "[Mfa]"


def test_a_field_between_the_parts_keeps_its_own_text() -> None:
    spans = SecretMatcher([CARD]).split_spans(["card 4111 1111", "Jane", "1111 1111"])
    assert spans == [[(5, 14, CARD)], [], [(0, 9, CARD)]]


def test_element_states_mask_a_split_secret_with_a_field_between_its_parts() -> None:
    from notte_core.element_state import mask_states

    placeholder = "[MfaPlaceholder]"
    digits = ["4", "8", "x", "2", "9", "1", "3"]
    states = {f"I{i + 1}": ElementState(value=digit) for i, digit in enumerate(digits)}
    masked = mask_states(states, {MFA: placeholder})
    assert [state.value for state in masked.values()] == [placeholder] * 2 + ["x"] + [placeholder] * 4


def test_a_field_ending_with_a_secret_s_start_keeps_its_own_text() -> None:
    matcher = SecretMatcher([CARD])
    spans = matcher.split_spans(["card 4111 1111", "1111 1111"])
    assert spans == [[(5, 14, CARD)], [(0, 9, CARD)]]


@pytest.mark.parametrize(
    ("secrets", "values"),
    [
        # a whole secret in one field is left to `contains_secret`
        ([CARD], [CARD, "1111"]),
        ([MFA], ["x", MFA]),
        # an incomplete code is not the secret
        ([MFA], ["4", "8", "2", "9", "1"]),
        # the parts out of order
        ([MFA], ["9", "1", "3", "4", "8", "2"]),
        # a secret too short to be matched formatted: its parts match unrelated fields side by side too often
        (["123"], ["1", "23"]),
        ([MFA], [MFA[:3]]),
        # an expiry is not in an apartment number followed by a ZIP code: the match ends inside a word
        (["12/28"], ["Apt 12", "28202"]),
        # nor with a field between them
        (["12/28"], ["Apt 12", "x", "28202"]),
        # an incomplete code with fields between its parts
        ([MFA], ["4", "x", "8", "2", "9", "y", "1"]),
    ],
)
def test_no_split_secret(secrets: list[str], values: list[str]) -> None:
    matcher = SecretMatcher(secrets)
    assert matcher.split_indices(values) == set()


def test_element_states_mask_a_secret_split_over_fields() -> None:
    from notte_core.element_state import SelectOption, mask_states

    placeholder = "[MfaPlaceholder]"
    states = {f"I{i + 1}": ElementState(value=digit, value_digest="d") for i, digit in enumerate(MFA)}
    states["I7"] = ElementState(value="Jane Doe")
    states["I8"] = ElementState(value="12", options=(SelectOption(value="12", label="December", selected=True),))
    masked = mask_states(states, {MFA: placeholder})
    for i in range(len(MFA)):
        assert masked[f"I{i + 1}"].value == placeholder
        assert masked[f"I{i + 1}"].value_digest is None
    assert masked["I7"] == states["I7"]
    assert masked["I8"] == states["I8"]
    assert mask_states(states, {}) == states


def test_a_split_secret_overlapping_a_whole_secret_leaves_neither_visible() -> None:
    from notte_core.element_state import mask_states

    passphrase = "private-passphrase 482"  # pragma: allowlist secret
    secrets = {passphrase: "[Passphrase]", MFA: "[MfaPlaceholder]"}
    # a field holding the passphrase right after a letter, the code's last digits in the next field
    states = {"I1": ElementState(value="x" + passphrase), "I2": ElementState(value="913")}
    values = [state.value or "" for state in mask_states(states, secrets).values()]
    assert not any("private" in value or "482" in value or "913" in value for value in values)
    # a short whole secret that wins over a split one masks the split one's parts with it
    assert SecretMatcher(["1-2-3", "3456"]).split_indices(["x1-2-3", "456"]) == {0, 1}


PASSWORD = "Tr4il-Mix9Kq"  # pragma: allowlist secret


@pytest.mark.parametrize(
    "shown",
    [PASSWORD.upper(), PASSWORD.lower(), PASSWORD.swapcase(), PASSWORD.title(), "TR4IL MIX9KQ", "tr4il\u200b-mix9kq"],
)
def test_a_secret_shown_in_another_letter_case_matches(shown: str) -> None:
    matcher = SecretMatcher([PASSWORD])
    assert matcher.contains_secret(shown)
    assert matcher.replace(f"Welcome back, {shown}!", {PASSWORD: "{{password}}"}) == "Welcome back, {{password}}!"


@pytest.mark.parametrize(
    ("secret", "shown"),
    [
        # the sharp s folds to `ss`: either spelling matches the other, and all of it is replaced
        ("Stra\u00dfe2024", "STRASSE2024"),
        ("STRASSE2024", "Stra\u00dfe2024"),
        ("Stra\u00dfe2024", "STRA\u1e9eE2024"),
        # a final sigma and a capital sigma are the same letter
        ("\u03bf\u03b4\u03c5\u03c3\u03c3\u03b5\u03b1\u03c2", "\u039f\u0394\u03a5\u03a3\u03a3\u0395\u0391\u03a3"),
        # a dotted capital I is an i
        ("\u0130stanbul1", "istanbul1"),
        ("\u0130stanbul1", "ISTANBUL1"),
        ("\u041f\u0430\u0440\u043e\u043b\u044c2024", "\u041f\u0410\u0420\u041e\u041b\u042c2024"),
        ("\u00c9l\u00e9onore7", "ELEONORE7"),
        ("\u1fb3bcd1234", unicodedata.normalize("NFD", "\u1fb3bcd1234")),
    ],
)
def test_a_non_ascii_secret_shown_in_another_letter_case_matches(secret: str, shown: str) -> None:
    matcher = SecretMatcher([secret])
    assert matcher.contains_secret(shown)
    assert matcher.replace(f"[{shown}]", {secret: "{{password}}"}) == "[{{password}}]"


def test_a_short_secret_stays_short_when_case_folding_expands_it() -> None:
    # `aßb` has three characters: it matches only exactly, though folded it spells `assb`
    matcher = SecretMatcher(["a\u00dfb"])
    assert matcher.contains_secret("a\u00dfb")
    assert not matcher.contains_secret("A S S B")
    assert not matcher.contains_secret("assb")


def test_a_combining_mark_folding_would_turn_into_a_letter_is_still_dropped() -> None:
    # the combining iota subscript is a mark here, as without case folding: dropped, not read as the letter iota
    matcher = SecretMatcher(["abcd1234"])
    assert matcher.contains_secret("ab\u0345cd1234")
    assert matcher.replace("[ab\u0345cd1234]", {"abcd1234": "{{password}}"}) == "[{{password}}]"


@pytest.mark.parametrize("shown", ["ALPHA----OMEGA", "Alpha----Omega", "aLpHa----oMeGa"])
def test_a_secret_with_a_long_separator_run_matches_itself_in_another_letter_case(shown: str) -> None:
    secret = "alpha----omega"  # pragma: allowlist secret
    matcher = SecretMatcher([secret])
    assert matcher.contains_secret(shown)
    assert matcher.replace(f"[{shown}]", {secret: "{{password}}"}) == "[{{password}}]"
    # other letters in its exact spelling are not the secret, whatever their case
    assert not matcher.contains_secret("ALPHA----OMEGO")


def test_a_secret_typed_as_it_is_keeps_its_placeholder_over_one_in_another_letter_case() -> None:
    # two secrets that differ only in case, with separator runs only their exact spellings match
    secrets = {"Stra\u00dfe----2024": "{{username}}", "STRASSE----2024": "{{password}}"}  # pragma: allowlist secret
    matcher = SecretMatcher(secrets)
    assert matcher.replace("Stra\u00dfe----2024", secrets) == "{{username}}"
    assert matcher.replace("STRASSE----2024", secrets) == "{{password}}"
    # shown in a third case, it is still masked
    assert matcher.replace("strasse----2024", secrets) in ("{{username}}", "{{password}}")


def test_other_letters_in_any_case_do_not_match() -> None:
    matcher = SecretMatcher([PASSWORD])
    assert not matcher.contains_secret("TR4IL-MIX9KR")
    assert not matcher.contains_secret("tr4il-mix8kq")


def test_element_state_masks_a_secret_echoed_in_another_letter_case() -> None:
    email = "Jane.Doe@Example.org"
    state = ElementState(value="JANE.DOE@EXAMPLE.ORG", value_digest="d", error="jane.doe@example.org is already taken")
    masked = state.masked({email: "{{email}}"})
    assert masked.value == "{{email}}"
    assert masked.value_digest is None
    assert masked.error == "{{email}} is already taken"


def test_a_secret_split_over_fields_in_another_letter_case_is_found() -> None:
    assert SecretMatcher(["Ab7cDe9f"]).split_indices(["AB7C", "de9F"]) == {0, 1}


def test_a_cut_value_ending_with_a_secret_s_start_in_another_letter_case_is_masked() -> None:
    state = ElementState(value="Phrase: CORRECT-HORSE-BAT", value_truncated=True)
    masked = state.masked({"correct-horse-battery": "{{phrase}}"})
    assert masked.value == "Phrase: {{phrase}}"


def test_replace_shown_masks_a_secret_the_page_shows_as_a_whole_word() -> None:
    """Text the page shows on its own: a secret is masked as a whole word, formatted only from six letters and
    digits, so the page's own words and numbers stay."""
    replacements = {
        "4111111111114111": "{{card_number}}",
        "12/28": "{{card_expiry}}",
        "8472": "{{pin}}",
        "li": "{{username}}",
        "12!@#$": "{{password}}",
    }
    matcher = SecretMatcher(replacements)
    assert matcher.replace_shown("Card ４１１１ １１１１ １１１１ ４１１１.", replacements) == "Card {{card_number}}."
    assert matcher.replace_shown("Paid by card=4111-1111-1111-4111&x", replacements) == "Paid by card={{card_number}}&x"
    assert matcher.replace_shown("Expires 12/28, PIN 8472", replacements) == "Expires {{card_expiry}}, PIN {{pin}}"
    # inside a longer number or word, reformatted while short, or too short to match formatted: the page's own
    # a secret with fewer than six letters and digits is matched only as typed, its symbols not counted
    assert matcher.replace_shown("pw 12!@#$.", replacements) == "pw {{password}}."
    texts = ("ref 41111111111141119", "Order 84721", "2 for $12, $28", "PIN 84 72", "Volume list", "li", "12 !@#$")
    for text in texts:
        assert matcher.replace_shown(text, replacements) == text


LOOKALIKE = "Password1234"  # pragma: allowlist secret
LOOKALIKE_PLACEHOLDER = "[PasswordPlaceholder]"


@pytest.mark.parametrize(
    "shown",
    [
        # Cyrillic а and о, Greek ο: NFKD leaves them as they are
        "P\u0430ssw\u043erd1234",
        "Passw\u03bfrd1234",
        # in capitals, the letters with a lookalike replaced: Cyrillic Р, А and Ѕ, Greek Ο
        "\u0420\u0410\u0405\u0405W\u039fRD1234",
        # Armenian օ, Cherokee Ꭺ
        "Passw\u0585rd1234",
        "P\u13aassword1234",
        # combined with the reformatting a page already does: separators, full width, invisible characters
        "P\u0430ss w\u043erd 1234",
        "\uff30\u0430\uff53\uff53\u200bw\u043erd\uff11\uff12\uff13\uff14",
        # an accented lookalike (Cyrillic а with a diaeresis)
        "P\u04d3ssword1234",
    ],
)
def test_a_secret_shown_with_lookalike_letters_matches(shown: str) -> None:
    """A page can echo a secret with some letters swapped for their lookalikes from another script: on screen and in a
    screenshot it reads as the secret (Unicode's confusables, UTS #39)."""
    matcher = SecretMatcher([LOOKALIKE])
    assert matcher.contains_secret(shown)
    assert matcher.replace(f"echo: {shown}.", {LOOKALIKE: LOOKALIKE_PLACEHOLDER}) == f"echo: {LOOKALIKE_PLACEHOLDER}."
    assert ElementState(value=shown, error=f"{shown} is wrong").masked({LOOKALIKE: LOOKALIKE_PLACEHOLDER}) == (
        ElementState(value=LOOKALIKE_PLACEHOLDER, error=f"{LOOKALIKE_PLACEHOLDER} is wrong")
    )


@pytest.mark.parametrize(
    ("secret", "shown"),
    [
        # Greek Η and Cyrillic Н look like H, though their small letters look like n: read by their shape
        ("Hello2024", "\u0397ello2024"),
        ("Hello2024", "\u041dELLO2024"),
        ("Hello2024", "\u0389ello2024"),
        # Cyrillic and Greek capitals that look like B, K, M, T, X
        ("BKMTX2024", "\u0412\u039a\u041c\u03a4\u0425" + "2024"),
        # Cyrillic І is I (its capital), Greek Ι too
        ("Info2024x", "\u0406nfo2024x"),
        ("Info2024x", "\u0399nfo2024x"),
    ],
)
def test_a_capital_lookalike_is_read_by_its_shape(secret: str, shown: str) -> None:
    matcher = SecretMatcher([secret])
    assert matcher.contains_secret(shown)
    assert matcher.replace(shown, {secret: "[S]"}) == "[S]"


def test_a_secret_in_another_script_still_matches_in_another_letter_case() -> None:
    """Reading capitals by their shape does not stop a Greek or Cyrillic secret from matching itself in another case:
    the text is read both ways."""
    for secret, shown in (
        ("\u03b7\u03b8\u03bf\u03c2\u03ba\u03b1\u03b9", "\u0397\u0398\u039f\u03a3\u039a\u0391\u0399"),
        ("\u043d\u043e\u0432\u043e\u0441\u0442\u044c", "\u041d\u041e\u0412\u041e\u0421\u0422\u042c"),
    ):
        assert SecretMatcher([secret]).replace(shown, {secret: "[S]"}) == "[S]"
        assert SecretMatcher([shown]).replace(secret, {shown: "[S]"}) == "[S]"


def test_a_secret_stored_with_lookalike_letters_matches_its_latin_spelling() -> None:
    stored = "P\u0430ssw\u043erd1234"
    matcher = SecretMatcher([stored])
    assert matcher.replace("Password1234", {stored: "[S]"}) == "[S]"
    assert matcher.replace(stored, {stored: "[S]"}) == "[S]"


def test_a_lookalike_symbol_stays_a_separator() -> None:
    """A box-drawing bar looks like l, but a page also writes one between the groups of a card number: it is read as
    a separator, not a letter."""
    matcher = SecretMatcher([CARD])
    assert matcher.replace("4111\u25021111\u25021111\u25021111", {CARD: CARD_PLACEHOLDER}) == CARD_PLACEHOLDER


@pytest.mark.parametrize(
    ("secret", "shown"),
    [
        # a secret holding Greek or Cyrillic capitals that look like Latin ones, shown with the Latin letters
        ("\u0397ello2024", "Hello2024"),
        ("\u041d\u0415LL\u041e2024", "HELLO2024"),
        ("\u0412\u039a\u041c\u03a4\u0425" + "2024", "BKMTX2024"),
    ],
)
def test_a_secret_stored_with_capital_lookalikes_matches_its_latin_spelling(secret: str, shown: str) -> None:
    matcher = SecretMatcher([secret])
    assert matcher.replace(shown, {secret: "[S]"}) == "[S]"
    assert matcher.replace(secret.lower(), {secret: "[S]"}) == "[S]"
    state = ElementState(value="x" * 194 + shown[:-2], value_truncated=True)
    assert state.masked({secret: "[S]"}).value == "x" * 194 + "[S]"


def test_a_long_separator_secret_stored_with_capital_lookalikes_matches_its_latin_spelling() -> None:
    secret = "\u0397ELLO----2024"  # pragma: allowlist secret
    assert SecretMatcher([secret]).replace("hello----2024", {secret: "[S]"}) == "[S]"


@pytest.mark.parametrize("shown", ["Password9999", "P\u0430ssword9999", "P\u0430sswrd1234", "Pa\u0436sword1234"])
def test_lookalikes_of_other_text_do_not_match(shown: str) -> None:
    assert not SecretMatcher([LOOKALIKE]).contains_secret(shown)


def test_a_secret_shown_with_lookalikes_on_its_own_is_masked_as_a_whole_word() -> None:
    matcher = SecretMatcher([LOOKALIKE])
    replacements = {LOOKALIKE: LOOKALIKE_PLACEHOLDER}
    assert matcher.replace_shown("Hi P\u0430ssw\u043erd1234!", replacements) == f"Hi {LOOKALIKE_PLACEHOLDER}!"
    # a longer word is no secret
    assert matcher.replace_shown("Hi P\u0430ssw\u043erd12345", replacements) == "Hi P\u0430ssw\u043erd12345"


def test_a_secret_with_a_long_separator_run_matches_its_lookalikes() -> None:
    secret = "alpha----omega"  # pragma: allowlist secret
    matcher = SecretMatcher([secret])
    for shown in ("\u0430lph\u0430----\u043emeg\u0430", "\u0391LPH\u0391----\u039fMEG\u0391"):
        assert matcher.replace(shown, {secret: "[S]"}) == "[S]", shown


def test_a_cut_value_ending_inside_a_secret_with_lookalikes_is_masked() -> None:
    state = ElementState(value="x" * 190 + "P\u0430ssw\u043erd12", value_truncated=True)
    assert state.masked({LOOKALIKE: LOOKALIKE_PLACEHOLDER}).value == "x" * 190 + LOOKALIKE_PLACEHOLDER
    by_shape = ElementState(value="x" * 192 + "\u0397ello20", value_truncated=True)
    assert by_shape.masked({"Hello2024": "[H]"}).value == "x" * 192 + "[H]"


def test_a_secret_split_over_fields_with_lookalikes_is_found_in_each() -> None:
    assert SecretMatcher([FILLED]).split_indices(["Qu\u043ekk\u0430", "L\u0430ntern", "7342"]) == {0, 1, 2}


def test_a_lookalike_letter_this_python_may_not_know_counts_as_a_letter_of_the_secret() -> None:
    """A letter of the lookalike table that this Python's Unicode data does not know yet (U+16EAA, assigned in Unicode
    17, unknown to Python 3.11 and 3.12) is a letter of the secret, also where its letters are counted unfolded: the
    secret is matched with symbols as separators, as its ASCII spelling is."""
    secret = "a\U00016eaa12"  # pragma: allowlist secret
    assert formatted_keeps_symbols(secret) is False
    assert SecretMatcher([secret]).replace("a/i/1/2", {secret: "[S]"}) == "[S]"
