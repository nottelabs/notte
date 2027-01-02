"""What `act()` / `choose()` send the models never holds a vault secret the page reformatted.

On a local page, `act()` types a vault card number and the page shows it again in its own format: in the field (in
groups of four), in the field's error message, in a JS `prompt()`'s default text. Every model request after that (the
decider's state and questions, the writer's context, the history of recent actions, `choose()`'s state) is checked
for the card's digits in any spelling, so a new model input that skips the masking fails here.
"""

import re
import unicodedata
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import TypeAlias

import pytest
import pytest_asyncio
from notte_browser.session import NotteSession
from notte_core.act import DecisionState, Question, WriteContext
from notte_core.credentials import CARD_NUMBER

from tests.act.fakes import FakeDecider
from tests.mock.mock_vault import MockVault
from tests.mock.web_page import serve_page

CARD = "5555555555554444"

# what each separator does to the field: the page regroups the digits as they are typed
_FORMAT = """
const card = document.getElementById('card');
card.addEventListener('input', () => {
  const digits = card.value.replace(/\\D/g, '').slice(0, 16);
  card.value = (digits.match(/.{1,4}/g) || []).join(SEPARATOR);
  ON_INPUT
});
"""


def _page(separator: str, on_input: str = "", extra: str = "") -> str:
    script = _FORMAT.replace("SEPARATOR", repr(separator)).replace("ON_INPUT", on_input)
    return f"""<!doctype html><html><head><title>Checkout</title></head><body>
<h1>Checkout</h1>
<label for="card">Card number</label>
<input id="card" name="cardnumber" autocomplete="cc-number" aria-describedby="err">
<div id="err" role="alert"></div>
<label for="memo">Memo</label><input id="memo" name="memo">
{extra}
<script>{script}</script>
</body></html>"""


# the error message repeats the card in full-width digits
_DECLINED_WIDE = """
document.getElementById('err').textContent =
  'Card ' + card.value.replace(/\\d/g, (d) => String.fromCharCode(0xff10 + Number(d))) + ' was declined';
card.setAttribute('aria-invalid', 'true');
"""

_DECLINED = """
document.getElementById('err').textContent = 'Card ' + card.value + ' was declined';
card.setAttribute('aria-invalid', 'true');
"""

_PROMPT = """<button id="verify" type="button"
  onclick="const v = document.getElementById('card').value; window.prompt('Confirm the card', v)">Verify card</button>"""


# the page repeats the card in a button, its title, a section heading, a select's new option and the page title
_ECHO = """
const pay = document.getElementById('pay');
pay.textContent = 'Pay with ' + card.value;
pay.title = 'card ' + card.value;
document.getElementById('saved').textContent = 'Saved card ' + card.value;
const option = document.createElement('option');
option.value = card.value;
option.textContent = 'Use ' + card.value;
document.getElementById('cards').replaceChildren(document.createElement('option'), option);
document.title = 'Checkout ' + card.value;
"""

_ECHOED = """<section><h2 id="saved">Saved card</h2><button id="pay" type="button">Pay</button></section>
<label for="cards">Saved cards</label><select id="cards"><option value="">Choose</option></select>"""


@pytest_asyncio.fixture(loop_scope="function")
async def session() -> AsyncIterator[NotteSession]:
    vault = MockVault()
    await vault.set_credit_card_async(
        card_holder_name="Jane Roe", card_number=CARD, card_cvv="123", card_full_expiration="12/30"
    )
    async with NotteSession(headless=True, vault=vault) as session:
        yield session


async def _ids(session: NotteSession) -> dict[str, str]:
    """Action id by element id attribute (`card` -> `I1`)."""
    _ = await session.aobserve()
    return {
        node.attributes.id_name: node.id
        for node in session.snapshot.interaction_nodes()
        if node.attributes is not None and node.attributes.id_name
    }


# a model request as JSON
Json: TypeAlias = "str | int | float | bool | None | list[Json] | dict[str, Json]"


def _leaks(value: Json, path: str = "$") -> list[str]:
    """The paths of the strings in `value` that hold the card's digits, in any spelling: full-width digits read as
    digits, and separators, spaces or other text between the digits left out before comparing."""
    if isinstance(value, str):
        return [path] if CARD in re.sub(r"[^0-9]", "", unicodedata.normalize("NFKC", value)) else []
    if isinstance(value, dict):
        return [leak for key, item in value.items() for leak in _leaks(item, f"{path}.{key}")]
    if isinstance(value, list):
        return [leak for i, item in enumerate(value) for leak in _leaks(item, f"{path}[{i}]")]
    return []


@dataclass
class _Requests:
    """The requests a decider got: the decider's states and questions, and the writer's contexts."""

    states: list[DecisionState]
    questions: list[dict[str, Question]]
    contexts: list[WriteContext]

    def json(self) -> Json:
        """All of them, as the models read them."""
        return {
            "states": [state.model_dump(mode="json") for state in self.states],
            "questions": [
                {name: question.model_dump(mode="json") for name, question in asked.items()} for asked in self.questions
            ],
            "contexts": [context.model_dump(mode="json") for context in self.contexts],
        }


def _model_requests(decider: FakeDecider, since: tuple[int, int, int] = (0, 0, 0)) -> _Requests:
    """Every request `decider` got since the counts `since` (states, questions, writer contexts)."""
    states, questions, contexts = since
    return _Requests(decider.states[states:], decider.questions[questions:], decider.contexts[contexts:])


def _counts(decider: FakeDecider) -> tuple[int, int, int]:
    return len(decider.states), len(decider.questions), len(decider.contexts)


async def _type_card(session: NotteSession, decider: FakeDecider, ids: dict[str, str]) -> None:
    decider.choices.append({"operation": "TYPE_TEXT", "type_text_target": ids["card"]})
    decider.texts.append(CARD_NUMBER)
    result = await session.aact("Enter the card number", decider=decider)
    assert result.status == "executed"
    # the vault typed the card, and the page reformatted it
    typed = await session.window.page.input_value("#card")
    assert re.sub(r"[^0-9]", "", unicodedata.normalize("NFKC", typed)) == CARD and typed != CARD


@pytest.mark.asyncio
@pytest.mark.parametrize(("separator", "wide"), [(" ", False), ("-", False), (".", False), (" ", True)])
async def test_a_card_the_field_reformats_reaches_no_decider_or_writer_request(
    session: NotteSession, separator: str, wide: bool
) -> None:
    await serve_page(session.window.page, _page(separator, on_input=_DECLINED_WIDE if wide else ""))
    ids = await _ids(session)
    decider = FakeDecider(choices=[])
    await _type_card(session, decider, ids)
    # the step before typing saw no card
    assert _leaks(_model_requests(decider).json()) == []

    since = _counts(decider)
    decider.choices.append({"operation": "DONE"})
    assert (await session.aact("Check the card field", decider=decider)).status == "done"
    # the writer, asked for the same field again
    decider.choices.append({"operation": "TYPE_TEXT", "type_text_target": ids["card"]})
    decider.texts.append(CARD_NUMBER)
    _ = await session.aact("Enter the card number again", decider=decider)

    requests = _model_requests(decider, since)
    assert requests.states and requests.contexts
    assert _leaks(requests.json()) == []
    # what the page shows on its own was already masked: the field now is too, as observe masks it
    observation = await session.aobserve()
    assert _leaks(observation.space.description) == []


@pytest.mark.asyncio
async def test_a_card_the_field_error_repeats_reaches_no_request_even_once_the_page_drops_it(
    session: NotteSession,
) -> None:
    await serve_page(session.window.page, _page("-", on_input=_DECLINED))
    ids = await _ids(session)
    decider = FakeDecider(choices=[])
    await _type_card(session, decider, ids)
    assert "was declined" in (await session.window.page.text_content("#err") or "")

    since = _counts(decider)
    # the next observation records the field's error for the history (`field_errors`)
    decider.choices.append({"operation": "TYPE_TEXT", "type_text_target": ids["memo"]})
    decider.texts.append("review memo")
    assert (await session.aact("Write a memo", decider=decider)).status == "executed"
    first = _model_requests(decider, since)
    # the error reached the decider, masked
    assert any("was declined" in str(element.get("error")) for element in first.states[0].elements)
    assert any(action.get("field_errors") for action in first.states[-1].recent_actions)

    # the page drops the card and its error: the history still holds the error it recorded
    _ = await session.window.page.evaluate(
        "() => { const c = document.getElementById('card'); c.value = ''; c.setAttribute('aria-invalid', 'false');"
        " document.getElementById('err').textContent = ''; }"
    )
    decider.choices.append({"answer": "Retry payment"})
    _ = await session.achoose("What next?", ["Continue checkout", "Retry payment"], decider=decider)
    decider.choices.append({"operation": "DONE"})
    _ = await session.aact("Confirm the checkout status", decider=decider)

    requests = _model_requests(decider, since)
    assert any(action.get("field_errors") for state in requests.states[1:] for action in state.recent_actions)
    assert _leaks(requests.json()) == []


@pytest.mark.asyncio
async def test_a_card_a_prompt_dialog_starts_with_reaches_no_writer_request(session: NotteSession) -> None:
    await serve_page(session.window.page, _page("-", extra=_PROMPT))
    ids = await _ids(session)
    decider = FakeDecider(choices=[])
    await _type_card(session, decider, ids)

    since = _counts(decider)
    # the click opens the prompt: the decider accepts it, the writer writes its text
    decider.choices += [{"operation": "CLICK", "click_target": ids["verify"]}, {"dialog": "ACCEPT"}]
    decider.texts.append("ok")
    assert (await session.aact("Verify the card", decider=decider)).status == "executed"

    requests = _model_requests(decider, since)
    prompts = [context for context in requests.contexts if context.field.get("kind") == "dialog prompt"]
    assert prompts, requests.contexts
    assert _leaks(requests.json()) == []


@pytest.mark.asyncio
async def test_a_card_the_page_repeats_around_the_field_reaches_no_request(session: NotteSession) -> None:
    await serve_page(session.window.page, _page(" ", on_input=_ECHO, extra=_ECHOED))
    ids = await _ids(session)
    decider = FakeDecider(choices=[])
    await _type_card(session, decider, ids)

    since = _counts(decider)
    decider.choices.append({"operation": "DONE"})
    _ = await session.aact("Check the payment", decider=decider)
    decider.choices.append({"answer": "Pay now"})
    _ = await session.achoose("What next?", ["Pay now", "Edit the card"], decider=decider)
    # the writer, for another field of the page
    decider.choices.append({"operation": "TYPE_TEXT", "type_text_target": ids["memo"]})
    decider.texts.append("review memo")
    _ = await session.aact("Write a memo", decider=decider)

    requests = _model_requests(decider, since)
    # the select's new option is offered, masked
    assert any(element.get("options") for state in requests.states for element in state.elements)
    assert requests.contexts
    assert _leaks(requests.json()) == []
