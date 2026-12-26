"""A vault secret the page echoes back is masked in every spelling a page, a browser or an HTML-to-Markdown converter
writes it in: behind any number of layers of URL, HTML and JSON escapes, and across markdown syntax that renders as
nothing between its characters. Scrape markdown (`mask_document`), observe and act (`ActPrivacy`) and the browser's
action space (`_mask_shown`) all read the same decoded views (`decoded_views`)."""

import html
import json
import re
import time
from collections.abc import Callable
from urllib.parse import quote, quote_plus

import html2text
import pytest
from markdownify import markdownify
from notte_browser.action_space import _mask_shown  # pyright: ignore[reportPrivateUsage]
from notte_core.act.privacy import ActPrivacy, mask_document
from notte_core.credentials.matching import decoded_views

CARD = "4111111111111111"  # pragma: allowlist secret
EMAIL = "real_user@example.com"  # pragma: allowlist secret
PASSWORD = "p@ss w0rd!x"  # pragma: allowlist secret
CVV = "737"  # pragma: allowlist secret
SECRETS = {
    CARD: "4242 4242 4242 4242",
    EMAIL: "user@example.org",
    PASSWORD: "mycoolpassword",  # pragma: allowlist secret
    CVV: "123",
}


def _url(value: str) -> str:
    return quote(value, safe="")


def _form(value: str) -> str:
    return quote_plus(value)


def _hex_refs(value: str) -> str:
    return "".join(f"&#x{ord(char):x};" for char in value)


def _decimal_refs(value: str) -> str:
    return "".join(f"&#{ord(char)};" for char in value)


def _json(value: str) -> str:
    return "".join(f"\\u{ord(char):04x}" for char in value)


def _json_string(value: str) -> str:
    return json.dumps(value)[1:-1]


def _all_percent(value: str) -> str:
    return "".join(f"%{byte:02x}" for byte in value.encode())


def _symbols_as_hex(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", lambda m: f"&#x{ord(m[0]):X};", value)


def _symbols_as_json(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", lambda m: f"\\u{ord(m[0]):04X}", value)


def _layers(*encoders: Callable[[str], str]) -> Callable[[str], str]:
    def encode(value: str) -> str:
        for encoder in encoders:
            value = encoder(value)
        return value

    return encode


ENCODINGS: dict[str, Callable[[str], str]] = {
    "double percent": _layers(_url, _url),
    "triple percent": _layers(_url, _url, _url),
    "double form": _layers(_form, _form),
    "form then percent": _layers(_form, _url),
    "every byte percent, lowercase": _all_percent,
    "every byte percent, twice": _layers(_all_percent, _url),
    "mixed case percent": lambda value: re.sub(r"%[0-9A-F]{2}", lambda m: m[0].lower(), _url(_url(value)), count=1),
    "hex references": _hex_refs,
    "symbols as hex references": _symbols_as_hex,
    "decimal references": _decimal_refs,
    "html escaped twice": _layers(html.escape, html.escape),
    "json escapes": _json,
    "symbols as json escapes": _symbols_as_json,
    "json escaped twice": _layers(_json, _json_string),
    "html entity inside percent": _layers(_hex_refs, _url),
    "percent inside html entity": _layers(_url, lambda value: value.replace("%", "&#37;")),
    "percent inside json": _layers(_url, _json),
}


@pytest.mark.parametrize("encode", ENCODINGS.values(), ids=ENCODINGS.keys())
@pytest.mark.parametrize("secret", [EMAIL, PASSWORD, CARD])
def test_a_secret_behind_layers_of_escapes_is_masked_in_scraped_markdown(
    secret: str, encode: Callable[[str], str]
) -> None:
    # (an encoding that leaves every character of a secret as it is, a card's digits URL-quoted, still has to match)
    shown = encode(secret)
    document = f"Review\n\n[profile](/u?next=%2Freview%3Fv%3D{shown}) and: {shown}.\n"

    masked = mask_document(document, SECRETS)

    assert shown not in masked
    assert masked.startswith("Review\n\n[profile](/u?next=%2Freview%3Fv%3D")
    assert masked.endswith(f") and: {SECRETS[secret]}.\n")


def test_the_reported_double_encoded_link_is_masked() -> None:
    document = "[profile](/u?next=%2Freview%3Femail%3Dreal_user%2540example.com)"

    assert mask_document(document, SECRETS) == "[profile](/u?next=%2Freview%3Femail%3Duser@example.org)"
    for shown in ("real_user&#x40;example.com", "real_user\\u0040example.com", "real_user&#64;example.com"):
        assert mask_document(f"Email: {shown}", SECRETS) == "Email: user@example.org"


@pytest.mark.parametrize(
    "shown",
    [
        "4111%201111%201111%201111",
        "4111+1111+1111+1111",
        "4111%25201111%25201111%25201111",
        "4111&#32;1111&#32;1111&#32;1111",
        "&#x34;111 1111 1111 1111",
        "\\u0034111\\u00201111\\u00201111\\u00201111",
    ],
)
def test_a_card_in_groups_behind_escapes_is_masked(shown: str) -> None:
    assert mask_document(f"Card: {shown}", SECRETS) == "Card: 4242 4242 4242 4242"
    privacy = ActPrivacy()
    privacy.remember_secrets(SECRETS)
    assert privacy.shown(f"https://shop.test/pay?card={shown}") == "https://shop.test/pay?card=4242 4242 4242 4242"


# what a page that shows each character of a secret in its own inline element becomes in markdown
SPLIT_PAGES = {
    "bold": "<p>Card: {}</p>".format("".join(f"<b>{d}</b>" for d in CARD)),
    "strong and em": "<p>Card: {}</p>".format("".join(f"<strong>{d}</strong><em></em>" for d in CARD)),
    "italic": "<p>Card: {}</p>".format("".join(f"<i>{d}</i>" for d in CARD)),
    "code": "<p>Card: {}</p>".format("".join(f"<code>{d}</code>" for d in CARD)),
    "strikethrough": "<p>Card: {}</p>".format("".join(f"<del>{d}</del>" for d in CARD)),
    "links": "<p>Card: {}</p>".format("".join(f'<a href="/d/{i}">{d}</a>' for i, d in enumerate(CARD))),
    "links with titles": "<p>Card: {}</p>".format("".join(f'<a href="/d" title="t{d}">{d}</a>' for d in CARD)),
    "images": "<p>Card: {}</p>".format("".join(f'<img src="/d{i}.png" alt="{d}">' for i, d in enumerate(CARD))),
    "groups in bold": "<p>Card: {}</p>".format(" ".join(f"<b>{CARD[i : i + 4]}</b>" for i in range(0, 16, 4))),
    "spaced bold, wrapped": "<p>Card: {}</p>".format(" ".join(f"<b>{d}</b>" for d in CARD * 2)),
    "email in bold letters": "<p>Email: {}</p>".format("".join(f"<b>{c}</b>" for c in EMAIL)),
}


def _html2text(page: str) -> str:
    converter = html2text.HTML2Text()
    return converter.handle(page)


@pytest.mark.parametrize("convert", [markdownify, _html2text], ids=["markdownify", "html2text"])
@pytest.mark.parametrize("page", SPLIT_PAGES.values(), ids=SPLIT_PAGES.keys())
def test_a_secret_split_over_inline_elements_is_masked_in_scraped_markdown(
    page: str, convert: Callable[[str], str]
) -> None:
    markdown = convert(page)
    secret = EMAIL if "Email" in page else CARD
    # the converter put markup between the characters: the text as written does not hold the secret
    assert secret not in markdown.replace("\\_", "_")

    masked = mask_document(markdown, SECRETS)

    visible = re.sub(r"[^0-9A-Za-z@.]", "", masked)
    assert re.sub(r"[^0-9A-Za-z@.]", "", secret) not in visible
    assert SECRETS[secret].replace(" ", "")[:8] in visible


@pytest.mark.parametrize(
    "markdown",
    [
        "Card: `4111`**1111**_1111_~~1111~~",
        "Card: [4111](/a 'x')[1111](</b>)![1111](/c.png \"t\")[1111](/d (t))",
        "Card: 4111<span>1111</span><sub>1111</sub>1111",
        "Card: **4111\n1111** 1111 1111",
    ],
)
def test_every_kind_of_inline_markup_is_read_through(markdown: str) -> None:
    masked = mask_document(markdown, SECRETS)

    assert "1111" not in masked
    assert masked.startswith("Card: ")


@pytest.mark.parametrize(
    "document",
    [
        # page text with markup and escapes but no secret
        "**Total**: 4111 1111, ref **4111111111111112** and [41](/a)[11](/b) `11`",
        "Order 4111%201111%2011112 for real_users%2540example.com, see &#x34;111 and \\u0034 _a_b_",
        "Mail real&#95;user@example.co and fake\\u005fuser@example.com",
        "Price: **12.30** \\*today\\* %ZZ &unknown; &#xZZ; \\u12 \\uD800 &#0; %C3 %FF",
    ],
)
def test_text_without_a_secret_is_unchanged(document: str) -> None:
    assert mask_document(document, SECRETS) == document
    privacy = ActPrivacy()
    privacy.remember_secrets(SECRETS)
    assert privacy.shown(document) == document
    assert privacy.text(document) == document
    assert _mask_shown(document, SECRETS) == document


def test_observe_masks_a_secret_behind_layers_of_escapes() -> None:
    privacy = ActPrivacy()
    privacy.remember_secrets(SECRETS)
    shown = "real_user%2540example.com"

    assert privacy.shown(f"https://x.test/u?next=%2Freview%3Femail%3D{shown}") == (
        "https://x.test/u?next=%2Freview%3Femail%3Duser@example.org"
    )
    assert privacy.shown("Signed in as real_user&#x40;example.com") == "Signed in as user@example.org"
    # in a description: the attribute that holds the link, and the page's text
    description = f'I1[:]<a href="/u?next={shown}">profile</a>\n_[:]Email: real_user\\u0040example.com'
    masked = privacy.shown(description, description=True)
    assert masked == "\n".join(['I1[:]<a href="/u?next=user@example.org">profile</a>', "_[:]Email: user@example.org"])
    # a caller's variable too (exact literals only, as `text` masks them)
    privacy.remember({"email": "jane.roe@corp.test"})
    assert privacy.text("Hi jane.roe%2540corp.test") == "Hi {{email}}"


def test_the_browser_action_space_masks_a_secret_behind_layers_of_escapes() -> None:
    assert _mask_shown("/u?next=%2Freview%3Femail%3Dreal_user%2540example.com", SECRETS) == (
        "/u?next=%2Freview%3Femail%3Duser@example.org"
    )
    assert _mask_shown("4111%25201111%25201111%25201111", SECRETS) == "4242 4242 4242 4242"
    assert _mask_shown("real_user&#x40;example.com", SECRETS) == "user@example.org"


def test_a_placeholder_already_written_is_kept_as_the_page_wrote_it() -> None:
    privacy = ActPrivacy()
    privacy.remember_secrets(SECRETS)
    written = 'I1[:]<a href="/u?e=user%2540example.org">user@example.org</a>'

    assert privacy.shown(written, description=True) == written


def test_decoded_views_map_each_character_back() -> None:
    text = "a%2540b&#x34;c**d**"
    views = {view.text: view for view in decoded_views(text)}
    markup = {view.text: view for view in decoded_views(text, markup=True)}

    # every layer: a secret can hold what looks like an escape (`a%40b` shown as `a%2540b`)
    assert set(views) == {"a%40b4c**d**", "a@b4c**d**"}
    assert views["a@b4c**d**"].original(1, 2) == (1, 6)  # `@` from `%2540`
    assert views["a@b4c**d**"].original(3, 4) == (7, 13)  # `4` from `&#x34;`
    assert markup["a@b4cd"].original(4, 6) == (13, 17)
    assert list(decoded_views("plain text, no escapes")) == []


@pytest.mark.timing
def test_decoding_a_large_document_costs_linear_time() -> None:
    document = ("%25" * 2000 + " **a**[b](/c) &amp; \\_ ") * 50 + " real_user%2540example.com"

    started = time.perf_counter()
    masked = mask_document(document, SECRETS)

    assert masked.endswith(" user@example.org")
    assert time.perf_counter() - started < 5


@pytest.mark.parametrize(
    ("document", "secret", "expected"),
    [
        # a JSON control escape of a secret holding one
        ("x " + json.dumps("ab\ncd")[1:-1] + " y", "ab\ncd", "x MASK y"),
        # a secret that holds what looks like an escape, found in a layer between the page's text and its last
        ("[x](/u?p=p%2540ss)", "p%40ss", "[x](/u?p=MASK)"),
        ("v%255Cu0061l", "v\\u0061l", "MASK"),
        # a `+` that only an outer layer of escapes hides, read as a space by a form
        ("1234%2B%2B%2B%2B5678", "12345678", "MASK"),
        # an escaped quote in a link title, and links whose syntax the match would cut in half
        ('Code: 1234[56](/a "title \\"here\\"")78', "12345678", "Code: MASK"),
        ("Code: 1234[56](/a)[78](/b)", "12345678", "Code: MASK"),
        # a named reference without its `;` decodes only its known start
        ("Value: &copytext;", "text", "Value: &copyMASK;"),
        # links and emphasis around the match that it does not cut stay whole
        ("[abcdef keep](/url)", "abcdef", "[MASK keep](/url)"),
        ("**Keep**%61bcd", "abcd", "**Keep**MASK"),
        ("Card: " + "".join(f"[{d}](/d/{i})" for i, d in enumerate("41111111")), "41111111", "Card: [MASK](/d/7)"),
        # a destination with nested parentheses
        ("12[a](https://example.com/a(b(c)d)e)345678", "12a345678", "MASK"),  # pragma: allowlist secret
        ("12[a](/a(b\\)c)d)345678", "12a345678", "MASK"),  # pragma: allowlist secret
        # tags and links counted apart, an emphasis the match leaves open taken with it
        ("<i>abc</i>[def](/u)", "abcdef", "MASK"),
        ("12**34**", "1234", "MASK"),
        # an underscore inside a word is the page's own, as CommonMark reads it
        ("Build ID: 12_34", "1234", "Build ID: 12_34"),
    ],
)
def test_escapes_and_markup_around_a_secret_are_masked_exactly(document: str, secret: str, expected: str) -> None:
    assert mask_document(document, {secret: "MASK"}) == expected  # pragma: allowlist secret


def test_a_longer_secret_behind_escapes_wins_over_a_shorter_one_as_written() -> None:
    privacy = ActPrivacy()
    privacy.remember_secrets({"alpha": "FIRST", "alpha@beta": "WHOLE"})  # pragma: allowlist secret

    assert privacy.text("alpha%2540beta") == "WHOLE"
    assert privacy.shown("alpha%2540beta") == "WHOLE"
    # nor over one with other whitespace than the page shows
    privacy.remember({"phrase": "prefix\t %61lpha"})
    assert privacy.text("prefix %61lpha") == "{{phrase}}"


def test_observe_masks_a_secret_split_over_lines_behind_escapes() -> None:
    from notte_browser.action_space import _mask_text_lines  # pyright: ignore[reportPrivateUsage]

    lines = ["_[:]%31%32%33%34", "_[:]%35%36%37%38"]
    _mask_text_lines(lines, [0, 1], {"12345678": "[redacted]"})

    assert lines == ["_[:][redacted]", "_[:][redacted]"]


def test_decoding_a_large_page_keeps_few_views_in_memory() -> None:
    import tracemalloc

    # a deep chain of escapes, a `+` and markup near the start of a long page: every layer and view is page-sized
    document = "%25252525252525252540 + **a** " + "x" * 1_000_000 + " real_user%2540example.com"

    tracemalloc.start()
    try:
        masked = mask_document(document, SECRETS)
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert masked.endswith(" user@example.org")
    # a few views at a time (4-byte position maps), not every layer's at once
    assert peak < 120 * len(document)


def test_text_decoded_into_a_placeholder_shape_hides_no_secret() -> None:
    privacy = ActPrivacy()
    privacy.remember_secrets({"alpha": "MASK"})  # pragma: allowlist secret

    assert privacy.shown("{{alpha%2562eta}}") == "{{MASK%2562eta}}"


def test_a_split_secret_is_matched_at_every_layer_of_its_lines() -> None:
    from notte_browser.action_space import _mask_text_lines  # pyright: ignore[reportPrivateUsage]

    # a secret holding what looks like an escape, its lines each quoted once more
    lines = ["_[:]p%2540ss", "_[:]word"]
    _mask_text_lines(lines, [0, 1], {"p%40ssword": "[redacted]"})  # pragma: allowlist secret

    assert lines == ["_[:][redacted]", "_[:][redacted]"]


@pytest.mark.timing
def test_a_long_run_of_underscores_costs_linear_time() -> None:
    document = "a" + "_" * 200_000 + "b"

    started = time.perf_counter()
    assert mask_document(document, SECRETS) == document
    # every underscore rescanned took seconds here
    assert time.perf_counter() - started < 2


def test_a_split_secret_is_matched_with_form_encoding_over_its_lines() -> None:
    from notte_browser.action_space import _mask_text_lines  # pyright: ignore[reportPrivateUsage]

    lines = ["_[:]%31%32%33%34%2B%2B%2B%2B", "_[:]%35%36%37%38"]
    _mask_text_lines(lines, [0, 1], {"12345678": "[redacted]"})  # pragma: allowlist secret

    assert lines == ["_[:][redacted]", "_[:][redacted]"]


def test_observe_lines_keep_one_decoded_view_each_in_memory() -> None:
    import tracemalloc

    from notte_browser.action_space import _mask_text_lines  # pyright: ignore[reportPrivateUsage]

    # two long lines with a deep chain of escapes and a `+`: every layer of each is line-sized
    line = "%25252525252525252540 + " + "x" * 500_000
    lines = [f"_[:]{line}", f"_[:]{line}"]

    tracemalloc.start()
    try:
        _mask_text_lines(lines, [0, 1], SECRETS)
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    # the current layer of each line (4-byte position maps), not every layer of every line at once
    assert peak < 120 * 2 * len(line)
