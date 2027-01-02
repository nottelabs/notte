"""`mask_recorded_action`: the copy of an action a result and the trajectory record, with vault secrets the page showed
back in its label, name, description or selectors replaced by their placeholders, however the page or the selector
encoded them."""

import time
from urllib.parse import quote, quote_plus

import pytest
from notte_browser.recorded_action import mask_recorded_action
from notte_core.actions import ClickAction, FillAction, FormFillAction, GotoAction, SelectDropdownOptionAction
from notte_core.credentials import EMAIL, PASSWORD
from notte_core.credentials.types import ValueWithPlaceholder
from notte_core.dom_tree import NodeSelectors

SECRET = "Sup3rS3cretPass"  # pragma: allowlist secret
SECRET_EMAIL = "real.user@example.com"  # pragma: allowlist secret
SECRET_CARD = "4111111111111111"  # pragma: allowlist secret
SECRETS = {SECRET: PASSWORD, SECRET_EMAIL: EMAIL, SECRET_CARD: "4242 4242 4242 4242"}


def _selectors(css: str = "html > body > button", **fields: str | list[str] | bool | None) -> NodeSelectors:
    values: dict[str, str | list[str] | bool | None] = {
        "css_selector": css,
        "xpath_selector": "html/body/button[1]",
        "in_iframe": False,
        "in_shadow_root": False,
        "iframe_parent_css_selectors": [],
        "notte_selector": "https://vault-test.example/:1:2",
        **fields,
    }
    return NodeSelectors.model_validate(values)


def _leaks(text: str) -> list[str]:
    spellings = (
        SECRET,
        SECRET.upper(),
        SECRET.lower(),
        SECRET_EMAIL,
        SECRET_EMAIL.upper(),
        "real.user",
        SECRET_CARD,
        "4111 1111",
        "4111+1111",
        "4111%201111",
    )
    return [spelling for spelling in spellings if spelling in text]


# how a page or a selector can write the secret in an element (its id, class, attribute, tag name, frame, URL)
@pytest.mark.parametrize(
    "css",
    [
        f'html > body > button.btn.{SECRET}[id="{SECRET}"]',
        f"html > body > button.btn.{SECRET.upper()}",
        f"html > body > button.btn.{SECRET[:5]}.{SECRET[5:]}",
        f"html > body > x-{SECRET.lower()}",
        f'a[href="/u?e={quote(SECRET_EMAIL)}"]',
        f'a[href="/u?e={quote(SECRET_EMAIL.upper())}"]',
        f'a[href="/u?e={quote(quote(SECRET_EMAIL))}"]',
        f'a[href="/p?c={quote("4111 1111 1111 1111")}"]',
        f'a[href="/p?c={quote_plus("4111 1111 1111 1111")}"]',
        'button[title="real.user&#64;example.com"]',
        'button[title="real\\.user\\40 example.com"]',
        f'button[aria-label="Sign in as {SECRET_EMAIL}"]',
    ],
)
def test_every_spelling_of_a_secret_in_a_selector_is_masked(css: str) -> None:
    action = ClickAction(id="B1", selector=_selectors(css))
    recorded = mask_recorded_action(action, SECRETS)
    assert _leaks(recorded.model_dump_json()) == []
    assert recorded is not action


def test_every_text_of_the_action_is_masked_and_the_action_itself_is_kept() -> None:
    selectors = _selectors(
        f'html > body > button[id="{SECRET}"]',
        xpath_selector=f"html/body/x-{SECRET.lower()}[1]",
        iframe_parent_css_selectors=[f'html > body > iframe[id="{SECRET}"]'],
        notte_selector=f"https://vault-test.example/?account={quote(SECRET_EMAIL)}:1:2",
        playwright_selector=f'internal:role=button[name="{SECRET}"i]',
        python_selector=f'page.get_by_role("button", name="{SECRET}")',
    )
    action = ClickAction(
        id="B1", selector=selectors, text_label=SECRET, accessible_name=f"Pay as {SECRET_EMAIL}", description=SECRET
    )
    before = action.model_dump_json()
    recorded = mask_recorded_action(action, SECRETS)
    assert _leaks(recorded.model_dump_json()) == []
    assert isinstance(recorded, ClickAction) and recorded.selector is not None
    assert recorded.text_label == PASSWORD and recorded.accessible_name == f"Pay as {EMAIL}"
    assert recorded.selector.css_selector == f'html > body > button[id="{PASSWORD}"]'
    assert recorded.id == "B1"
    # the action, and the selectors it shares with the snapshot's node, are left as they are
    assert action.model_dump_json() == before
    assert action.selector is selectors and selectors.css_selector == f'html > body > button[id="{SECRET}"]'


def test_an_action_without_a_secret_is_recorded_as_it_is() -> None:
    action = ClickAction(id="B1", selector=_selectors('html > body > button[id="go"]'), text_label="Go")
    assert mask_recorded_action(action, SECRETS) is action
    assert mask_recorded_action(action, {}) is action


def test_placeholders_already_in_a_text_are_kept() -> None:
    # a secret inside its own placeholder (`coolpass` in `mycoolpassword`): the label observe masked stays as it is
    secrets = {"coolpass": PASSWORD}
    action = ClickAction(id="B1", selector=_selectors(f"button.{PASSWORD}"), text_label=PASSWORD)
    recorded = mask_recorded_action(action, secrets)
    assert isinstance(recorded, ClickAction) and recorded.selector is not None
    assert recorded.text_label == PASSWORD and recorded.selector.css_selector == f"button.{PASSWORD}"
    # unless another secret runs past it: the page wrote `mycoolpass` and a secret after it
    other = {"coolpass": PASSWORD, "swordXY9": "{{other}}"}
    shown = mask_recorded_action(ClickAction(id="B1", text_label=f"{PASSWORD}XY9"), other)
    assert isinstance(shown, ClickAction) and shown.text_label is not None and "swordXY9" not in shown.text_label


def test_a_vault_value_is_recorded_as_its_placeholder() -> None:
    value = ValueWithPlaceholder(SECRET, PASSWORD)
    action = FillAction(id="I2", selector=_selectors("input#pw"), value=value)
    recorded = mask_recorded_action(action, SECRETS)
    assert isinstance(recorded, FillAction) and recorded.value is value
    assert _leaks(recorded.model_dump_json()) == []


def test_other_page_values_of_an_action_are_masked() -> None:
    # an option act picked whose value the page set to the secret, a goto to a link holding it
    select = SelectDropdownOptionAction(id="S1", value=SECRET_EMAIL, selector=_selectors("select"))
    goto = GotoAction(url=f"https://vault-test.example/u?e={quote(SECRET_EMAIL)}")
    for action in (select, goto):
        assert _leaks(mask_recorded_action(action, SECRETS).model_dump_json()) == []


@pytest.mark.timing
def test_a_text_repeating_a_placeholder_is_masked_in_linear_time() -> None:
    # a page can repeat a placeholder that holds its own secret many times: each repetition is checked on its own
    # window, never on the whole text
    secrets = {"coolpass": PASSWORD}
    label = f"{PASSWORD} " * 100_000 + "coolpass"
    started = time.perf_counter()
    recorded = mask_recorded_action(ClickAction(id="B1", text_label=label), secrets)
    elapsed = time.perf_counter() - started
    assert isinstance(recorded, ClickAction) and recorded.text_label is not None
    assert recorded.text_label == f"{PASSWORD} " * 100_000 + PASSWORD
    assert elapsed < 5, elapsed


def test_overlapping_secrets_are_masked_whole() -> None:
    # the matcher takes its matches apart: the first secret must not leave the rest of the second visible
    secrets = {"abcdefgh": "{{one}}", "fghijklmn": "{{two}}"}
    recorded = mask_recorded_action(ClickAction(id="B1", text_label="x abcdefghijklmn y"), secrets)
    assert isinstance(recorded, ClickAction) and recorded.text_label == "x {{one}}{{two}} y"
    # a placeholder that holds both is kept as it is, and the secrets around it are still joined
    holding = {"abcdefgh": "{{abcdefghijklmn}}", "fghijklmn": "{{two}}"}
    label = "{{abcdefghijklmn}} abcdefghijklmn"
    recorded = mask_recorded_action(ClickAction(id="B1", text_label=label), holding)
    assert isinstance(recorded, ClickAction)
    assert recorded.text_label == "{{abcdefghijklmn}} {{abcdefghijklmn}}{{two}}"


def test_a_secret_encoded_twice_is_masked() -> None:
    # its first decoding still shows no secret (`%40`, upper case), its second does
    css = f'a[href="/u?e={quote(quote(SECRET_EMAIL.upper()))}"]'
    recorded = mask_recorded_action(ClickAction(id="B1", selector=_selectors(css)), SECRETS)
    assert _leaks(recorded.model_dump_json()) == []
    assert isinstance(recorded, ClickAction) and recorded.selector is not None
    assert recorded.selector.css_selector == f'a[href="/u?e={EMAIL}"]'


def test_a_long_secret_in_another_letter_case_is_masked_inside_a_word() -> None:
    recorded = mask_recorded_action(ClickAction(id="B1", text_label=f"x{SECRET.upper()}y"), SECRETS)
    assert isinstance(recorded, ClickAction) and recorded.text_label == f"x{PASSWORD}y"
    # a short one is left to the matcher, which masks it exactly as typed anywhere, in another letter case at most as
    # a whole word: it would rewrite unrelated words
    short = {"abc12": "{{code}}"}
    for label, expected in (("xABC12y", "xABC12y"), ("xabc12y", "x{{code}}y")):
        recorded = mask_recorded_action(ClickAction(id="B1", text_label=label), short)
        assert isinstance(recorded, ClickAction) and recorded.text_label == expected, label


def test_an_encoded_secret_around_overlapping_secrets_is_masked_whole() -> None:
    # the encoded spelling of the long secret is found before the short ones inside it are replaced
    secrets = {"abcdefgh": "{{one}}", "fghijklmn": "{{two}}", "abcdefghijklmn!HiddenSuffix2027": "{{password}}"}
    recorded = mask_recorded_action(ClickAction(id="B1", text_label="x abcdefghijklmn%21HiddenSuffix2027 y"), secrets)
    assert isinstance(recorded, ClickAction) and recorded.text_label == "x {{password}} y"


def test_a_field_of_fixed_values_is_never_masked() -> None:
    # a secret that reads like a control value (`commit`) leaves the control as it is, and the record valid
    goto = GotoAction(url="https://vault-test.example/commit", wait_until="commit")
    recorded = mask_recorded_action(goto, {"commit": PASSWORD})
    assert isinstance(recorded, GotoAction) and recorded.wait_until == "commit"
    assert recorded.url == f"https://vault-test.example/{PASSWORD}"
    assert GotoAction.model_validate_json(recorded.model_dump_json()) == recorded


def test_the_plain_values_of_a_form_are_masked() -> None:
    value = ValueWithPlaceholder(SECRET, PASSWORD)
    form = FormFillAction(value={"email": SECRET_EMAIL, "current_password": value})
    recorded = mask_recorded_action(form, SECRETS)
    assert isinstance(recorded, FormFillAction)
    assert recorded.value["email"] == EMAIL and recorded.value["current_password"] is value
    assert _leaks(recorded.model_dump_json()) == []
    # the action itself is left as it is
    assert form.value["email"] == SECRET_EMAIL


@pytest.mark.timing
def test_a_long_run_of_overlapping_secrets_is_masked_in_linear_time() -> None:
    # every position starts a match of a short secret: one run of overlapping spans as long as the text
    started = time.perf_counter()
    recorded = mask_recorded_action(ClickAction(id="B1", text_label="a" * 200_000), {"aa": "{{x}}", "aaa": "{{y}}"})
    elapsed = time.perf_counter() - started
    assert isinstance(recorded, ClickAction) and recorded.text_label is not None
    assert "aa" not in recorded.text_label
    assert elapsed < 5, elapsed


def test_a_reformatted_secret_around_a_shorter_one_is_masked_whole() -> None:
    # the matcher reads the password reformatted (a separator inside); the shorter secret inside it must not break it up
    secrets = {"abcdefgh": "{{one}}", "abcdefghHiddenSuffix2027": "{{password}}"}
    recorded = mask_recorded_action(ClickAction(id="B1", text_label="x abcdefgh-HiddenSuffix2027 y"), secrets)
    assert isinstance(recorded, ClickAction) and recorded.text_label is not None
    assert "HiddenSuffix2027" not in recorded.text_label


def test_a_short_secret_is_held_to_its_own_length_not_its_encoding() -> None:
    # URL-quoted, the five-character secret is longer than the threshold; in another letter case, inside a word, it is
    # still left to the matcher
    recorded = mask_recorded_action(ClickAction(id="B1", text_label="xA%2BB%2BCy"), {"a+b+c": "{{code}}"})
    assert isinstance(recorded, ClickAction) and recorded.text_label == "xA%2BB%2BCy"


def test_a_secret_inside_braces_is_masked() -> None:
    # text shaped like a placeholder protects nothing inside it; the session's own placeholders are kept
    secrets = {SECRET: PASSWORD, "abc12": "{{code}}", "coolpass": "{{coolpass-x}}"}
    for label, expected in (
        (f"{{{{{SECRET}}}}}", f"{{{{{PASSWORD}}}}}"),
        ("{{abc12}}", "{{{{code}}}}"),
        ("{{code}} and {{coolpass-x}}", "{{code}} and {{coolpass-x}}"),
    ):
        recorded = mask_recorded_action(ClickAction(id="B1", text_label=label), secrets)
        assert isinstance(recorded, ClickAction) and recorded.text_label == expected, label


def test_an_encoded_password_around_a_shorter_secret_is_masked_whole() -> None:
    # URL-quoted twice: masking the shorter secret in the text as written would break up the password its decoded
    # spelling shows whole
    secrets = {"abcdefgh": "{{one}}", "abcdefghijklmn!HiddenSuffix2027": "{{password}}"}
    text = "x abcdefghijklmn%2521HiddenSuffix2027 y"
    recorded = mask_recorded_action(ClickAction(id="B1", text_label=text), secrets)
    assert isinstance(recorded, ClickAction) and recorded.text_label == "x {{password}} y"


def test_a_secret_inside_another_secrets_placeholder_is_kept() -> None:
    # observe masked the username already; the cardholder's name inside its placeholder is not masked again
    secrets = {"alice": "cooljohnny1567", "john": "John Doe"}
    recorded = mask_recorded_action(ClickAction(id="B1", text_label="cooljohnny1567 and john"), secrets)
    assert isinstance(recorded, ClickAction) and recorded.text_label == "cooljohnny1567 and John Doe"


def test_a_secret_running_past_a_placeholder_is_masked() -> None:
    # the password starts inside the username's placeholder: it is masked with the end of the placeholder
    secrets = {"alice": "cooljohnny1567", "1567ABCD": PASSWORD}
    recorded = mask_recorded_action(ClickAction(id="B1", text_label="cooljohnny1567ABCD"), secrets)
    assert isinstance(recorded, ClickAction) and recorded.text_label is not None
    assert "1567ABCD" not in recorded.text_label and recorded.text_label.endswith(PASSWORD)


def test_matches_left_as_they_are_do_not_outweigh_a_masked_spelling() -> None:
    # the short secret's case-changed matches inside words are left as they are; the email, URL-quoted twice, is
    # masked in its decoded spelling whatever they weigh
    secrets = {"a+b+c": "{{code}}", SECRET_EMAIL: EMAIL}
    label = "xA%2BB%2BCy " * 8 + quote(quote(SECRET_EMAIL.upper()))
    recorded = mask_recorded_action(ClickAction(id="B1", text_label=label), secrets)
    assert isinstance(recorded, ClickAction) and recorded.text_label is not None
    assert _leaks(recorded.text_label) == [] and "REAL.USER" not in recorded.text_label
    assert recorded.text_label.endswith(EMAIL)
