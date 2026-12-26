"""The model-agnostic part of `act()`: questions built from an observed page, strict answer validation,
mapping answers to notte actions, history and the loop helper. No browser, no model."""

from typing import Any

import pytest
from notte_core.act import ActHistory, ActResult, Answer, Answers, ObservedPage, act_until_done
from notte_core.act.errors import InvalidDecisionError
from notte_core.act.prompts import DIALOG_COVERS_PAGE, TYPE_TEXT_RANGE
from notte_core.act.space import (
    TypedValue,
    accessible_names,
    accessible_text,
    act_questions,
    build_act_space,
    changed_beyond,
    covered_by_dialog,
    description_lines,
    field_errors,
    interpret,
    label_elements,
    label_mode,
    page_state,
    readback,
    same_value,
    substitute_variables,
    target_action,
    validate_answer,
)
from notte_core.actions import (
    CheckAction,
    ClickAction,
    FillAction,
    InteractionAction,
    ScrollDownAction,
    SelectDropdownOptionAction,
)
from notte_core.element_state import ElementState, SelectOption
from notte_core.snapshot import ViewportData

from tests.act.fakes import answer

DESCRIPTION = """_[:]Sign in
I1[:]<input type="text" name="email"></input>
I2[:]<input type="checkbox" name="remember"></input>
I3[:]<select name="country"></select>
I4[:]<input role="combobox" name="city"></input>
B1[:]<button type="submit">Sign in</button>
L1[:]<a href="/help">Help</a>"""


def _actions() -> list[InteractionAction]:
    return [
        FillAction(id="I1", value="<sample_value>", text_label="email"),
        CheckAction(id="I2", value=True, text_label="remember"),
        SelectDropdownOptionAction(id="I3", value="<sample_value>", text_label="country"),
        SelectDropdownOptionAction(id="I4", value="<sample_value>", text_label="city"),
        ClickAction(id="B1", text_label="Sign in"),
        ClickAction(id="L1", text_label="Help"),
    ]


STATES = {
    "I1": ElementState(value="jane@"),
    "I2": ElementState(checked=False),
    "I3": ElementState(
        value="us",
        options=(
            SelectOption(value="", label="Choose"),
            SelectOption(value="fr", label="France"),
            SelectOption(value="us", label="United States", selected=True),
            SelectOption(value="xx", label="Closed", disabled=True),
        ),
    ),
}


def _page(states: dict[str, ElementState] | None = None, **kwargs: Any) -> ObservedPage:
    fields: dict[str, Any] = dict(
        url="https://example.test/login",
        title="Login",
        description=DESCRIPTION,
        actions=_actions(),
        viewport=ViewportData(
            scroll_x=0, scroll_y=0, viewport_width=1280, viewport_height=720, total_width=1280, total_height=2000
        ),
        states=STATES if states is None else states,
        fingerprint="fp",
    )
    fields.update(kwargs)
    return ObservedPage(**fields)


def test_description_lines_index_rendered_elements_by_id() -> None:
    lines = description_lines(DESCRIPTION)
    assert lines["I1"] == '<input type="text" name="email"></input>'
    assert "_" not in lines and len(lines) == 6


def test_build_act_space_with_live_state() -> None:
    space = build_act_space(_page())
    elements = {e["index"]: e for e in space.elements}

    assert elements["I1"]["value"] == "jane@" and elements["I1"]["operations"] == ["TYPE_TEXT", "CLICK"]
    assert elements["I2"]["checked"] is False and elements["I2"]["role"] == "checkbox"
    # options that are selected or disabled are not SELECT targets
    assert elements["I3"]["value"] == "United States"
    assert elements["I3"]["options"] == [
        {"index": "I3:1", "label": "Choose", "value": ""},
        {"index": "I3:2", "label": "France", "value": "fr"},
    ]
    assert elements["I4"]["role"] == "combobox"
    assert set(space.targets["SELECT"]) == {"I3:1", "I3:2"}
    assert set(space.targets["TYPE_TEXT"]) == {"I1", "I4"}
    assert set(space.targets["CLICK"]) == {"I1", "I2", "I4", "B1", "L1"}
    # scrolled to the top of a long page: no SCROLL_UP
    assert list(space.controls) == ["SCROLL_DOWN", "PRESS_ENTER", "GO_BACK", "WAIT"]
    assert set(space.operations) == {"CLICK", "TYPE_TEXT", "SELECT", *space.controls, "DONE", "BLOCKED"}


def test_a_field_the_page_marks_invalid_shows_its_error() -> None:
    states = {
        **STATES,
        "I1": ElementState(value="jane@", invalid=True, error="Enter a valid email for jane@"),
        "I4": ElementState(value="", error="Required field"),
    }
    space = build_act_space(_page(states), display_text=lambda text: text.replace("jane@", "{{email}}"))
    elements = {e["index"]: e for e in space.elements}
    assert elements["I1"]["invalid"] is True and elements["I1"]["error"] == "Enter a valid email for {{email}}"
    assert "invalid" not in elements["I4"] and elements["I4"]["error"] == "Required field"
    assert "invalid" not in elements["I3"] and "error" not in elements["I3"]
    # the target questions see it too
    assert space.targets["TYPE_TEXT"]["I1"].criteria["error"] == "Enter a valid email for {{email}}"
    assert space.targets["CLICK"]["I4"].criteria["error"] == "Required field"
    # the fields with an error, in page order, named
    page = _page(states)
    names = accessible_names(page)
    assert field_errors(page) == [f"{names['I1']}: Enter a valid email for jane@", f"{names['I4']}: Required field"]
    assert field_errors(_page({"I1": ElementState(value="x", invalid=True)})) == [f"{names['I1']}: invalid"]
    assert field_errors(_page()) == []


def test_an_error_the_browser_cut_masks_the_start_of_a_protected_value() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember({"card": "4242424242424242"})
    cut = ElementState(value="", invalid=True, error="Card 42424242 is declined, try 4242", error_truncated=True)
    whole = ElementState(value="", invalid=True, error="Code 4242 is wrong")
    states = {**STATES, "I1": cut, "I4": whole}
    space = build_act_space(_page(states), display_text=privacy.text, display_cut=privacy.cut_text)
    elements = {e["index"]: e for e in space.elements}
    # the browser cut the message inside the card number it repeats: its visible start is masked
    assert elements["I1"]["error"] == "Card 42424242 is declined, try {{card}}"
    # a message that was not cut is masked only where a whole protected value appears
    assert elements["I4"]["error"] == "Code 4242 is wrong"
    names = accessible_names(_page(states))
    assert field_errors(_page(states), display_cut=privacy.cut_text)[0] == (
        f"{names['I1']}: Card 42424242 is declined, try {{{{card}}}}"
    )


def test_cut_text_masks_a_protected_value_whose_whitespace_the_page_collapsed() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember({"phrase": "alpha  betaSecret"})
    assert privacy.cut_text("x" * 140 + " alpha bet") == "x" * 140 + " {{phrase}}"


def _typed(text: str, value: str | None = None) -> TypedValue:
    return TypedValue(text=text, value=text if value is None else value)


def test_a_field_holding_another_form_of_what_was_typed_shows_it() -> None:
    states = {
        **STATES,
        "I1": ElementState(value="11000"),
        "I4": ElementState(value="(141) 555-5012"),
    }
    typed = {"I1": _typed("110 00"), "I3": _typed("us"), "I4": _typed("+1 415 555 0123"), "B1": _typed("x")}
    space = build_act_space(_page(states), typed=typed)
    elements = {e["index"]: e for e in space.elements}
    # the same letters and digits: the page's own format of the value
    assert elements["I1"]["typed"] == "110 00" and elements["I1"]["reformatted"] is True
    assert space.targets["TYPE_TEXT"]["I1"].criteria["reformatted"] is True
    # the option whose value was typed
    assert elements["I3"]["typed"] == "us" and elements["I3"]["reformatted"] is True
    # a mask that cut a digit: changed, not reformatted
    assert elements["I4"]["typed"] == "+1 415 555 0123" and "reformatted" not in elements["I4"]
    # nothing to say about a field holding what was typed, or one act did not type in
    same = build_act_space(_page({**STATES, "I1": ElementState(value="110 00")}), typed={"I1": _typed("110 00")})
    assert "typed" not in same.elements[0]
    assert all("typed" not in e for e in build_act_space(_page(states)).elements)
    # a value the vault typed: the field holds the secret, the action its placeholder, compared masked
    masked = build_act_space(
        _page({**STATES, "I1": ElementState(value="jane@x.org")}),
        display_text=lambda text: text.replace("jane@x.org", "[EmailPlaceholder]"),
        typed={"I1": _typed("[EmailPlaceholder]")},
    )
    assert "typed" not in masked.elements[0]
    # a page that cleared what was typed: changed
    cleared = build_act_space(_page({**STATES, "I1": ElementState(value="")}), typed={"I1": _typed("110 00")})
    assert cleared.elements[0]["typed"] == "110 00" and "reformatted" not in cleared.elements[0]


def test_a_variable_is_compared_by_its_value_and_shown_as_its_template() -> None:
    # the writer answered {{zip}}, the browser got "110 00", the page keeps "11000"
    space = build_act_space(
        _page({**STATES, "I1": ElementState(value="11000")}),
        display_text=lambda text: text.replace("110 00", "{{zip}}"),
        typed={"I1": _typed("{{zip}}", "110 00")},
    )
    assert space.elements[0]["typed"] == "{{zip}}" and space.elements[0]["reformatted"] is True
    assert readback(_typed("{{zip}}", "110 00"), ElementState(value="110 00")) == "same"
    assert readback(_typed("x"), ElementState(value="y" * 200, value_truncated=True)) is None
    assert readback(_typed("x"), ElementState(filled=True)) is None


def test_same_value_compares_letters_and_digits() -> None:
    assert same_value("110 00", "11000") and same_value("+1 415-555-0123", "+1 (415) 555 0123")
    assert same_value("Praha", "PRAHA")
    # a country code the page added keeps the value; a short value inside a longer one is another value
    assert same_value("512345678", "+48 512 345 678") and not same_value("12", "1234")
    # only a country code: a digit the page added without one, or a suffix, makes another value
    assert not same_value("12345678", "0 12345678") and not same_value("12345678", "12345678-9")
    assert not same_value("512345678", "+4812 512 345 678")
    assert not same_value("+48 512 345 678", "+1 48 512 345 678")
    assert not same_value("1000", "10000") and not same_value("0612345678", "612345678")
    assert not same_value("+1 415 555 0123", "(141) 555-5012") and not same_value("California", "Cal")
    assert not same_value("-", "")
    state = ElementState(value="CA", options=(SelectOption(value="CA", label="California", selected=True),))
    assert same_value("CA", "California", state) and same_value("california", "California", state)


def test_same_value_keeps_the_sign_and_decimal_part_of_a_number() -> None:
    assert not same_value("-100", "100") and not same_value("1.5", "15") and not same_value("1.50", "150")
    assert not same_value("-1234", "1234") and not same_value("1000", "1000.5")
    assert same_value("100", "100.00") and same_value("1,5", "1.5") and same_value("-3", "-3.0")


def test_same_value_compares_an_email_whole() -> None:
    # the punctuation of an email is part of it: another address is not a reformatted one
    assert not same_value("john.smith@example.com", "johnsmith@example.com")
    assert not same_value("ana-ruiz@example.com", "anaruiz@example.com")
    # only its case and the spaces around it can change
    assert same_value("Jane@Example.com", "jane@example.com") and same_value(" jane@example.com", "jane@example.com")


def test_same_value_reads_one_separator_before_three_digits_as_a_thousands_separator() -> None:
    # pages group amounts: "1,000" (or "12.500") can be the 1000 typed
    assert same_value("1000", "1,000") and same_value("1,000", "1000") and same_value("12500", "12.500")
    # ...or a decimal number: both readings are kept
    assert same_value("1,500", "1.5") and same_value("1.5", "1,500")
    # other separators keep their meaning
    assert not same_value("1.5", "15") and not same_value("1000", "1,0000") and not same_value("100", "1,000")


def test_a_sorted_column_shows_its_sort_order() -> None:
    # after a sort, the header's `aria-sort` is the only sign of the order: its sort button carries it
    description = DESCRIPTION + '\nB2[:]<span role="button" aria_label="Age: Activate to invert sorting"></span>'
    actions = [*_actions(), ClickAction(id="B2", text_label="")]
    space = build_act_space(
        _page(description=description, actions=actions, states={**STATES, "B2": ElementState(sort="ascending")})
    )
    elements = {e["index"]: e for e in space.elements}
    assert elements["B2"]["sort"] == "ascending"
    assert "sort" not in elements["B1"]


def test_build_act_space_without_live_state_types_the_select_option() -> None:
    # without live state, a native select is set by typing its option label
    space = build_act_space(_page(states={}))
    assert "SELECT" not in space.targets
    assert space.targets["TYPE_TEXT"]["I3"].kind == "select_text"
    assert "value" not in next(e for e in space.elements if e["index"] == "I1")


def test_questions_have_one_target_question_per_operation() -> None:
    space = build_act_space(_page())
    questions = act_questions(space, "sign in")
    assert set(questions) == {"operation", "click_target", "type_text_target", "select_target"}
    criteria = questions["select_target"].criteria["I3:2"]
    assert criteria["element"] == '[I3:2] <select name="country"></select> → France'
    assert criteria["current_value"] == "United States"
    assert questions["operation"].instructions["goal"] == "sign in"


def _answers(**choices: str) -> tuple[Answers, Any]:
    space = build_act_space(_page())
    questions = act_questions(space, "sign in")
    answers = {name: answer(choices.get(name, list(q.criteria)[0]), list(q.criteria)) for name, q in questions.items()}
    return Answers(answers=answers, model="fake"), space


@pytest.mark.parametrize(
    ("choices", "expected"),
    [
        ({"operation": "CLICK", "click_target": "B1"}, ClickAction(id="B1")),
        ({"operation": "CLICK", "click_target": "I2"}, CheckAction(id="I2", value=True)),
        ({"operation": "SELECT", "select_target": "I3:2"}, SelectDropdownOptionAction(id="I3", value="fr")),
    ],
)
def test_interpret_maps_answers_to_actions(choices: dict[str, str], expected: InteractionAction) -> None:
    answers, space = _answers(**choices)
    decision = interpret(answers, space)
    assert decision.target is not None
    action = target_action(decision.target, None)
    assert action.type == expected.type and action.id == expected.id
    assert getattr(action, "value", None) == getattr(expected, "value", None)


def test_interpret_fill_and_controls() -> None:
    answers, space = _answers(operation="TYPE_TEXT", type_text_target="I1")
    decision = interpret(answers, space)
    assert decision.target is not None
    fill = target_action(decision.target, "jane@example.com")
    assert isinstance(fill, FillAction) and fill.value == "jane@example.com"

    answers, space = _answers(operation="SCROLL_DOWN")
    decision = interpret(answers, space)
    assert decision.target is None and decision.control is not None
    assert isinstance(decision.control.action, ScrollDownAction)


def test_only_the_chosen_operation_target_is_validated() -> None:
    answers, space = _answers(operation="CLICK", click_target="B1")
    # a malformed answer on an unused head does not matter
    answers.answers["select_target"] = Answer(choice="nope", probabilities={}, confidence=2.0)
    assert interpret(answers, space).target is not None


@pytest.mark.parametrize(
    "bad",
    [
        Answer(choice="C", probabilities={"A": 0.5, "B": 0.5}, confidence=0.5),  # not an option
        Answer(choice="A", probabilities={"A": 1.0}, confidence=0.5),  # options missing
        Answer(choice="A", probabilities={"A": 0.6, "B": 0.6}, confidence=0.5),  # does not sum to 1
        Answer(choice="B", probabilities={"A": 0.7, "B": 0.3}, confidence=0.5),  # not the most probable
        Answer(choice="A", probabilities={"A": 0.7, "B": 0.3}, confidence=float("nan")),
        Answer(choice="A", probabilities={"A": 1.2, "B": -0.2}, confidence=0.5),
    ],
)
def test_validate_answer_is_strict(bad: Answer) -> None:
    with pytest.raises(InvalidDecisionError):
        _ = validate_answer(Answers(answers={"q": bad}, model="m"), "q", {"A": "a", "B": "b"})


def test_validate_answer_missing_question() -> None:
    with pytest.raises(InvalidDecisionError, match="no answer"):
        _ = validate_answer(Answers(answers={}, model="m"), "q", {"A": "a"})


def test_substitute_variables() -> None:
    variables = {"email": "jane@example.com", "name": "Jane"}
    assert substitute_variables("{{ name }} <{{email}}>", variables) == "Jane <jane@example.com>"
    assert substitute_variables("{{unknown}} stays", variables) == "{{unknown}} stays"


def test_signature_changes_with_state_and_label() -> None:
    page = _page()
    assert page.signature("I1") != _page(states={**STATES, "I1": ElementState(value="x")}).signature("I1")
    assert page.signature("B1") == _page(states={}).signature("B1")
    assert page.signature("Z9") is None


def test_history_fills_page_changed_on_next_observation() -> None:
    from notte_core.act.runner import ActHistoryEntry

    history = ActHistory()
    history.entries.append(ActHistoryEntry(action="Sign in", kind="CLICK", text=None, fingerprint="a"))
    history.observed(_page(fingerprint="b"))
    history.entries.append(ActHistoryEntry(action="Help", kind="CLICK", text=None, fingerprint="b"))
    history.observed(_page(fingerprint="b"))
    history.entries.append(ActHistoryEntry(action="x", kind="TYPE_TEXT", text="t", fingerprint="b", pending=False))
    history.observed(_page(fingerprint="c"))
    assert [e["page_changed"] for e in history.recent()] == [True, False, None]
    for i in range(20):
        history.entries.append(ActHistoryEntry(action=str(i), kind="CLICK", text=None, fingerprint="z"))
    assert len(history.recent()) == 10


class _ScriptedSession:
    def __init__(self, results: list[ActResult]) -> None:
        self.results: list[ActResult] = results
        self.calls: int = 0

    def act(self, instruction: str, /, **kwargs: Any) -> ActResult:
        assert kwargs["raise_on_failure"] is False
        self.calls += 1
        return self.results.pop(0)


def _result(status: str = "executed", fingerprint: str = "a", operation: str = "CLICK") -> ActResult:
    return ActResult.model_validate(
        {"instruction": "go", "status": status, "fingerprint": fingerprint, "operation": operation}
    )


def test_act_until_done_stops_on_done() -> None:
    session = _ScriptedSession([_result(fingerprint="a"), _result(fingerprint="b"), _result("done", "c")])
    assert [r.status for r in act_until_done(session, "go")] == ["executed", "executed", "done"]


def test_act_until_done_stops_after_three_unchanged_actions() -> None:
    session = _ScriptedSession([_result(fingerprint="a") for _ in range(10)])
    results = act_until_done(session, "go")
    # the 4th decision sees the same page as the first: 3 actions changed nothing
    assert len(results) == 4


def _select(value: str, element: str = "I7", fingerprint: str | None = None) -> ActResult:
    return ActResult.model_validate(
        {
            "instruction": "go",
            "status": "executed",
            "fingerprint": fingerprint or value,
            "operation": "SELECT",
            "target": f"{element}:1",
            "action": SelectDropdownOptionAction(id=element, value=value),
        }
    )


def test_act_until_done_stops_when_actions_on_one_element_alternate() -> None:
    # each SELECT changes the value, so the page is never unchanged: 1900, 1901, 1900, 1901, ...
    session = _ScriptedSession([_select("1900" if i % 2 == 0 else "1901") for i in range(20)])
    assert [r.action for r in act_until_done(session, "go")] == [
        SelectDropdownOptionAction(id="I7", value=v) for v in ("1900", "1901", "1900", "1901")
    ]


def test_act_until_done_goes_on_when_alternating_actions_are_on_different_elements() -> None:
    # "Add to cart" then "Next item", twice: progress, not a loop
    results = [_select("a", "I1", "p1"), _select("b", "I2", "p2"), _select("a", "I1", "p3"), _select("b", "I2", "p4")]
    session = _ScriptedSession([*results, _result("done", "p5")])
    assert len(act_until_done(session, "go")) == 5


def _wait(changed: bool, fingerprint: str = "a") -> ActResult:
    """A WAIT whose watch of the page saw it change (`changed`), or not: what `wait_for_change` returns."""
    import datetime as dt

    from notte_core.act.wait import wait_result

    started = dt.datetime.now(dt.timezone.utc)
    return ActResult.model_validate(
        {
            "instruction": "go",
            "status": "executed",
            "fingerprint": fingerprint,
            "operation": "WAIT",
            "execution": wait_result("changed" if changed else "unchanged", started, 3000),
        }
    )


def test_act_until_done_ignores_a_few_waits_and_respects_the_budget() -> None:
    # waiting on a page that loads: a few WAITs, below the limit, are not a loop
    session = _ScriptedSession([_wait(changed=False) for _ in range(10)])
    assert len(act_until_done(session, "go", max_steps=4)) == 4


def test_act_until_done_stops_after_waits_through_which_the_page_changed_nothing() -> None:
    # a page that never renders: WAIT after WAIT, nothing changes, until the budget ran out
    session = _ScriptedSession([_wait(changed=False, fingerprint="blank") for _ in range(60)])
    # 5 WAITs saw nothing, and the 6th decision was taken on the same page: nothing changed after the 5th either
    assert len(act_until_done(session, "go", max_steps=60)) == 6


def test_act_until_done_goes_on_when_the_sixth_wait_sees_a_change() -> None:
    # five quiet WAITs, then the page renders while the sixth watches it
    results = [_wait(changed=False) for _ in range(5)] + [_wait(changed=True)]
    session = _ScriptedSession([*results, _step("b", "CLICK", "B1"), _result("done", "c")])
    assert len(act_until_done(session, "go", max_steps=20)) == 8


def test_act_until_done_goes_on_when_the_page_changed_after_the_last_wait() -> None:
    # a button rendered during the 5th WAIT, in a way its watch missed: the next decision sees another page
    results = [_wait(changed=False) for _ in range(5)]
    session = _ScriptedSession([*results, _step("b", "CLICK", "B1"), _result("done", "c")])
    assert len(act_until_done(session, "go", max_steps=20)) == 7


def test_act_until_done_goes_on_waiting_while_the_page_text_changes() -> None:
    # "Preparing report: 40%": the text changes, the fingerprint (URL and controls) does not
    session = _ScriptedSession([_wait(changed=True) for _ in range(10)])
    assert len(act_until_done(session, "go", max_steps=10)) == 10


def test_act_until_done_goes_on_waiting_while_the_page_changes_between_waits() -> None:
    # the page loads while act observes and decides, and is quiet while each WAIT watches it
    session = _ScriptedSession([_wait(changed=False, fingerprint=f"p{i}") for i in range(10)])
    assert len(act_until_done(session, "go", max_steps=10)) == 10


def test_act_until_done_counts_only_waits_in_a_row() -> None:
    # another action between the WAITs (a scroll) starts the count again
    results = [_wait(changed=False) for _ in range(4)]
    results += [_step("a", "SCROLL_DOWN")]
    results += [_wait(changed=False) for _ in range(4)]
    session = _ScriptedSession([*results, _result("done", "r")])
    assert len(act_until_done(session, "go", max_steps=20)) == 10


def test_act_errors_rehydrate_from_their_serialized_form() -> None:
    from notte_core.act import InvalidDecisionError, NoActionFoundError
    from notte_core.observation import SerializedError

    error = SerializedError.from_exception(NoActionFoundError("go", "blocked")).to_exception()
    assert isinstance(error, NoActionFoundError) and error.result is None and "go" in error.dev_message
    retry = SerializedError.from_exception(InvalidDecisionError("bad")).to_exception()
    assert isinstance(retry, InvalidDecisionError) and retry.should_retry_later


def test_signature_includes_the_frame_path() -> None:
    from notte_core.dom_tree import NodeSelectors

    def page(frames: list[str]) -> ObservedPage:
        selectors = NodeSelectors(
            css_selector="button",
            xpath_selector="html/body/button",
            in_iframe=True,
            in_shadow_root=False,
            iframe_parent_css_selectors=frames,
        )
        actions = [ClickAction(id="B1", text_label="Submit", selector=selectors)]
        return _page(states={}, actions=actions)

    # the same button in another frame is another target
    assert page(["iframe#a"]).signature("B1") != page(["iframe#b"]).signature("B1")


def test_an_aria_spin_button_is_set_by_typing_its_value() -> None:
    # a div with the role (the APG toolbar's font size) gets an M id and a click action; a click changes nothing
    description = """### Content of 'WebArea' component with text 'body content'
_[:]Font size
M1[:]<div tabindex="0" role="spinbutton">14 Point</div>"""
    actions: list[InteractionAction] = [ClickAction(id="M1", text_label="14 Point", accessible_name="Font size")]
    page = _page(description=description, actions=actions, states={"M1": ElementState(value="14 Point")})
    space = build_act_space(page, labels="accessible")
    assert space.elements == [
        {"index": "M1", "label": "Font size", "role": "spinbutton", "operations": ["TYPE_TEXT"], "value": "14 Point"}
    ]
    assert space.targets["TYPE_TEXT"]["M1"].kind == "fill"
    assert space.operations["TYPE_TEXT"].endswith(TYPE_TEXT_RANGE)


def test_slider_and_spinbutton_share_one_numeric_typing_instruction() -> None:
    description = """I1[:]<div role="slider" aria-label="Volume">20</div>
M1[:]<div role="spinbutton" aria-label="Font size">14</div>"""
    actions: list[InteractionAction] = [
        FillAction(id="I1", value="20", accessible_name="Volume"),
        ClickAction(id="M1", accessible_name="Font size"),
    ]
    states = {"I1": ElementState(value="20"), "M1": ElementState(value="14")}
    space = build_act_space(_page(description=description, actions=actions, states=states), labels="accessible")
    assert {e["role"] for e in space.elements} == {"slider", "spinbutton"}
    assert all(e["operations"] == ["TYPE_TEXT"] for e in space.elements)
    assert space.operations["TYPE_TEXT"].count(TYPE_TEXT_RANGE) == 1


def test_a_cut_select_is_set_by_typing_any_of_its_options() -> None:
    # a year select listing 1900-1949 of 1900-2100: the wanted 1990 is not among its options
    options = tuple(SelectOption(value=str(y), label=str(y), selected=y == 1900) for y in range(1900, 1950))
    states = {"I3": ElementState(value="1900", options=options, options_truncated=True)}
    space = build_act_space(_page(states=states))
    element = next(e for e in space.elements if e["index"] == "I3")
    # what is listed is shown, the list said to be cut
    assert element["more_options"] is True and [o["label"] for o in element["options"]][:2] == ["1901", "1902"]
    # no listed option to pick for a value that is not listed: typing sets any of them
    assert element["operations"] == ["TYPE_TEXT"]
    assert not any(target.element_id == "I3" for target in space.targets.get("SELECT", {}).values())
    assert space.targets["TYPE_TEXT"]["I3"].kind == "select_text"


def test_multiple_select_is_flagged() -> None:
    options = (SelectOption(value="a", label="A"), SelectOption(value="b", label="B"))
    space = build_act_space(_page(states={"I3": ElementState(options=options, multiple=True)}))
    assert next(e for e in space.elements if e["index"] == "I3")["multiple"] is True


def test_act_until_done_does_not_count_scrolls_as_unchanged() -> None:
    session = _ScriptedSession([_result(fingerprint="a", operation="SCROLL_DOWN") for _ in range(10)])
    assert len(act_until_done(session, "go", max_steps=7)) == 7


def _step(fingerprint: str, operation: str = "CLICK", target: str | None = None) -> ActResult:
    return ActResult.model_validate(
        {
            "instruction": "go",
            "status": "executed",
            "fingerprint": fingerprint,
            "operation": operation,
            "target": target,
        }
    )


def test_act_until_done_stops_when_a_cycle_through_two_pages_repeats() -> None:
    # Checkout on the cart, then back from the sign-in page it opens (a new URL each time): the 3rd Checkout stops
    steps = [_step("cart", "CLICK", "B4") if i % 2 == 0 else _step(f"login{i}", "GO_BACK") for i in range(20)]
    assert len(act_until_done(_ScriptedSession(steps), "go", max_steps=20)) == 5


def test_act_until_done_stops_when_a_longer_cycle_repeats() -> None:
    # cart → sign-in → home → cart, each page with its own action
    cycle = [_step("cart", "CLICK", "L21"), _step("login", "CLICK", "L1"), _step("home", "CLICK", "B7")]
    assert len(act_until_done(_ScriptedSession(cycle * 6), "go", max_steps=18)) == 7


def test_act_until_done_stops_when_scrolls_go_back_and_forth() -> None:
    steps = [_step("p", "SCROLL_DOWN" if i % 2 == 0 else "SCROLL_UP") for i in range(20)]
    assert len(act_until_done(_ScriptedSession(steps), "go", max_steps=20)) == 5


def test_act_until_done_stops_when_scrolls_go_back_and_forth_over_changing_pages() -> None:
    # each scroll lands on a new fingerprint (lazy content): 4 down and 4 up within 12 actions
    steps = [_step(f"p{i}", "SCROLL_DOWN" if i % 2 == 0 else "SCROLL_UP") for i in range(20)]
    assert len(act_until_done(_ScriptedSession(steps), "go", max_steps=20)) == 8


def test_act_until_done_goes_on_when_reading_a_long_page() -> None:
    # down through a long page, one look back up, then on
    steps = [_step(f"p{i}", "SCROLL_UP" if i == 6 else "SCROLL_DOWN") for i in range(12)]
    assert len(act_until_done(_ScriptedSession(steps), "go", max_steps=12)) == 12


def test_act_until_done_goes_on_when_scrolling_back_up_once() -> None:
    # down three times to a field, up twice to the button above it: one change of direction, not a cycle
    steps = [_step("p", "SCROLL_DOWN") for _ in range(3)] + [_step("p", "SCROLL_UP") for _ in range(2)]
    steps += [_step(f"next{i}", "CLICK", f"B{i}") for i in range(3)]
    count = len(steps)
    assert len(act_until_done(_ScriptedSession(steps), "go", max_steps=count)) == count


def test_act_until_done_stops_when_an_action_repeats_between_scrolls_on_one_page() -> None:
    # a submit that fails on a form whose page never changes, with a scroll after each try
    steps = [_step("form", "CLICK", "B2") if i % 2 == 0 else _step("form", "SCROLL_DOWN") for i in range(20)]
    assert len(act_until_done(_ScriptedSession(steps), "go", max_steps=20)) == 5


def test_act_until_done_goes_on_when_the_same_action_runs_on_new_pages() -> None:
    # "Load more" then a scroll, on a list that grows each time: the page is never the same
    steps = [
        _step(f"list{i // 2}", "CLICK", "B9") if i % 2 == 0 else _step(f"list{i // 2}x", "SCROLL_DOWN")
        for i in range(12)
    ]
    assert len(act_until_done(_ScriptedSession(steps), "go", max_steps=12)) == 12


def test_act_until_done_ignores_repeats_outside_the_window() -> None:
    # the same Continue on the same form 3 times, 12 actions apart: not a cycle
    filler = [_step(f"f{i}", "TYPE_TEXT", f"I{i}") for i in range(6)]
    steps = [_step("form", "CLICK", "B2"), *filler, _step("form", "CLICK", "B2"), *filler, _step("form", "CLICK", "B2")]
    count = len(steps)
    assert len(act_until_done(_ScriptedSession(steps), "go", max_steps=count)) == count


def _signature(tag: str, text: str, value: Any = None, checked: Any = None, options: Any = None) -> list[Any]:
    return [tag, text, value, checked, None, None, None, None, None, None, None, None, None, None, options, [], False]


def test_signature_baseline_must_match_the_observation() -> None:
    from notte_core.act.freshness import Signatures

    page = _page()
    current = Signatures(
        {
            "url": page.url,
            "elements": {
                "B1": _signature("BUTTON", "SIGN IN"),
                "I1": _signature("INPUT", "", value="jane@"),
                "I2": _signature("INPUT", "", checked=False),
                "I3": _signature(
                    "SELECT",
                    "",
                    value="us",
                    options=[[o.value, o.label, o.selected, o.disabled] for o in STATES["I3"].options or ()],
                ),
            },
        }
    )
    assert all(current.consistent(page, element_id) for element_id in ("B1", "I1", "I2", "I3"))

    changed = Signatures(
        {
            "url": page.url,
            "elements": {
                # changed between the observation and the baseline read
                "B1": _signature("BUTTON", "Delete account"),
                "L1": _signature("BUTTON", "Help"),
                "I1": _signature("INPUT", "", value="other"),
                "I2": _signature("INPUT", "", checked=True),
                "I3": _signature("SELECT", "", value="fr", options=[["fr", "France", True, False]]),
            },
        }
    )
    assert not any(changed.consistent(page, element_id) for element_id in ("B1", "L1", "I1", "I2", "I3"))
    assert not changed.consistent(page, "missing")


@pytest.mark.asyncio
async def test_vault_secrets_typed_earlier_are_masked() -> None:
    from notte_core.act import run_act
    from notte_core.observation import ExecutionResult

    from tests.act.fakes import FakeDecider

    vault_email = "jane.private@example.test"
    page = _page(
        states={"I1": ElementState(value=vault_email)}, description=DESCRIPTION + f"\n_[:]Signed in as {vault_email}"
    )

    class Driver:
        has_vault: bool = True

        def secret_replacements(self) -> dict[str, str]:
            return {vault_email: "user@example.org"}

        async def observe(self, observation: Any) -> ObservedPage:  # pyright: ignore[reportUnusedParameter]
            return page

        async def is_fresh(self, page: ObservedPage, element_id: str | None, *, focus: bool = False) -> bool:  # pyright: ignore[reportUnusedParameter]
            return True

        async def execute(self, action: Any, raise_on_failure: bool, **_: Any) -> ExecutionResult:  # pyright: ignore[reportUnusedParameter]
            raise AssertionError("not executed")

    decider = FakeDecider(choices=[{"operation": "DONE"}])
    _ = await run_act(Driver(), decider, ActHistory(), "check the account", raise_on_failure=False)
    assert vault_email not in decider.states[0].model_dump_json()
    assert "user@example.org" in decider.states[0].model_dump_json()


@pytest.mark.asyncio
async def test_a_scroll_that_failed_is_not_offered_again_on_the_same_page() -> None:
    import datetime as dt

    from notte_core.act import run_act
    from notte_core.observation import ExecutionResult

    from tests.act.fakes import FakeDecider

    pages = [_page(fingerprint="a"), _page(fingerprint="a"), _page(fingerprint="b")]
    observed: list[ObservedPage] = []

    class Driver:
        has_vault: bool = False

        def secret_replacements(self) -> dict[str, str]:
            return {}

        async def observe(self, observation: Any) -> ObservedPage:  # pyright: ignore[reportUnusedParameter]
            observed.append(pages.pop(0))
            return observed[-1]

        async def is_fresh(self, page: ObservedPage, element_id: str | None, *, focus: bool = False) -> bool:  # pyright: ignore[reportUnusedParameter]
            return True

        async def execute(self, action: Any, raise_on_failure: bool, **_: Any) -> ExecutionResult:  # pyright: ignore[reportUnusedParameter]
            now = dt.datetime.now()
            return ExecutionResult(action=action, success=False, message="Scroll failed.", started_at=now, ended_at=now)

    decider = FakeDecider(choices=[{"operation": "SCROLL_DOWN"}, {"operation": "DONE"}, {"operation": "DONE"}])
    history = ActHistory()
    first = await run_act(Driver(), decider, history, "go", raise_on_failure=False)
    assert first.operation == "SCROLL_DOWN"
    # same page: the failed direction is gone, the other one stays
    _ = await run_act(Driver(), decider, history, "go", raise_on_failure=False)
    assert "SCROLL_DOWN" not in decider.questions[1]["operation"].criteria
    # the page changed: offered again
    _ = await run_act(Driver(), decider, history, "go", raise_on_failure=False)
    assert "SCROLL_DOWN" in decider.questions[2]["operation"].criteria


@pytest.mark.asyncio
async def test_a_scroll_that_worked_offers_the_failed_direction_again() -> None:
    import datetime as dt

    from notte_core.act import run_act
    from notte_core.actions import ScrollDownAction
    from notte_core.observation import ExecutionResult

    from tests.act.fakes import FakeDecider

    # the fingerprint ignores the scroll position: the page stays "a" while it scrolls
    viewport = ViewportData(
        scroll_x=0, scroll_y=500, viewport_width=1280, viewport_height=720, total_width=1280, total_height=2000
    )
    pages = [_page(fingerprint="a", viewport=viewport) for _ in range(3)]

    class Driver:
        has_vault: bool = False

        def secret_replacements(self) -> dict[str, str]:
            return {}

        async def observe(self, observation: Any) -> ObservedPage:  # pyright: ignore[reportUnusedParameter]
            return pages.pop(0)

        async def is_fresh(self, page: ObservedPage, element_id: str | None, *, focus: bool = False) -> bool:  # pyright: ignore[reportUnusedParameter]
            return True

        async def execute(self, action: Any, raise_on_failure: bool, **_: Any) -> ExecutionResult:  # pyright: ignore[reportUnusedParameter]
            now = dt.datetime.now()
            down = isinstance(action, ScrollDownAction)
            return ExecutionResult(
                action=action, success=not down, message="Scroll failed." if down else "", started_at=now, ended_at=now
            )

    decider = FakeDecider(choices=[{"operation": "SCROLL_DOWN"}, {"operation": "SCROLL_UP"}, {"operation": "DONE"}])
    history = ActHistory()
    _ = await run_act(Driver(), decider, history, "go", raise_on_failure=False)
    _ = await run_act(Driver(), decider, history, "go", raise_on_failure=False)
    assert "SCROLL_DOWN" not in decider.questions[1]["operation"].criteria
    # scrolling up moved the page: down can work again
    _ = await run_act(Driver(), decider, history, "go", raise_on_failure=False)
    assert "SCROLL_DOWN" in decider.questions[2]["operation"].criteria


@pytest.mark.asyncio
async def test_another_action_offers_the_failed_direction_again() -> None:
    import datetime as dt

    from notte_core.act import run_act
    from notte_core.actions import ScrollUpAction
    from notte_core.observation import ExecutionResult

    from tests.act.fakes import FakeDecider

    # a click can scroll the page (an element brought into view) without changing its fingerprint
    viewport = ViewportData(
        scroll_x=0, scroll_y=500, viewport_width=1280, viewport_height=720, total_width=1280, total_height=2000
    )
    pages = [_page(fingerprint="a", viewport=viewport) for _ in range(3)]

    class Driver:
        has_vault: bool = False

        def secret_replacements(self) -> dict[str, str]:
            return {}

        async def observe(self, observation: Any) -> ObservedPage:  # pyright: ignore[reportUnusedParameter]
            return pages.pop(0)

        async def is_fresh(self, page: ObservedPage, element_id: str | None, *, focus: bool = False) -> bool:  # pyright: ignore[reportUnusedParameter]
            return True

        async def execute(self, action: Any, raise_on_failure: bool, **_: Any) -> ExecutionResult:  # pyright: ignore[reportUnusedParameter]
            now = dt.datetime.now()
            up = isinstance(action, ScrollUpAction)
            return ExecutionResult(
                action=action, success=not up, message="Scroll failed." if up else "", started_at=now, ended_at=now
            )

    decider = FakeDecider(
        choices=[{"operation": "SCROLL_UP"}, {"operation": "CLICK", "click_target": "B1"}, {"operation": "DONE"}]
    )
    history = ActHistory()
    _ = await run_act(Driver(), decider, history, "go", raise_on_failure=False)
    _ = await run_act(Driver(), decider, history, "go", raise_on_failure=False)
    assert "SCROLL_UP" not in decider.questions[1]["operation"].criteria
    _ = await run_act(Driver(), decider, history, "go", raise_on_failure=False)
    assert "SCROLL_UP" in decider.questions[2]["operation"].criteria


@pytest.mark.asyncio
async def test_choose_masks_protected_options() -> None:
    from notte_core.act import run_choose

    from tests.act.fakes import FakeDecider

    email = "jane.private@example.test"
    page = _page()

    class Driver:
        has_vault: bool = False

        def secret_replacements(self) -> dict[str, str]:
            return {}

        async def observe(self, observation: Any) -> ObservedPage:  # pyright: ignore[reportUnusedParameter]
            return page

    history = ActHistory()
    history.privacy.remember({"email": email})
    decider = FakeDecider(choices=[{"answer": "{{email}}"}, {"answer": "option 2"}])
    choice = await run_choose(Driver(), decider, history, "Which account is shown?", [email, "another account"])  # pyright: ignore[reportArgumentType]
    assert email not in decider.questions[0]["answer"].model_dump_json()
    assert choice.choice == email and set(choice.probabilities) == {email, "another account"}

    # masked, both would be "{{email}}": numbered instead
    choice = await run_choose(Driver(), decider, history, "Which one?", ["{{email}}", email])  # pyright: ignore[reportArgumentType]
    assert list(decider.questions[1]["answer"].criteria) == ["option 1", "option 2"]
    assert email not in decider.questions[1]["answer"].model_dump_json()
    assert choice.choice == email


ACCESSIBLE_DESCRIPTION = """### Content of 'WebArea' component with text 'body content'
_[:]Sign in to Example
_[:]Username or email address
I1[:]<input type="text" name="login"></input>
I2[:]<input type="checkbox" name="remember"></input>
_[:]Keep me signed in
I3[:]<select name="country"></select>
I4[:]<input type="search" aria_label="Search the docs" placeholder="Search"></input>
B1[:]<input type="submit" value="Sign in" name="commit"></input>
B2[:]<button type="button">Sign in with
a passkey</button>
L1[:]<a href="/help"></a>
_[:]A sentence that is far too long to be the label of the field right after it, so it is not used as one.
I5[:]<input type="text" name="code" placeholder="123456"></input>
### Content of 'dialog' component with text 'Cookies'
B3[:]<button>Accept</button>"""


def _accessible_page(**kwargs: Any) -> ObservedPage:
    actions: list[InteractionAction] = [
        FillAction(id="I1", value="<sample_value>", text_label="login"),
        CheckAction(id="I2", value=True, text_label="remember"),
        SelectDropdownOptionAction(id="I3", value="<sample_value>", text_label="country"),
        FillAction(id="I4", value="<sample_value>", text_label="Search the docs"),
        ClickAction(id="B1", text_label="commit"),
        ClickAction(id="B2", text_label="Sign in with a passkey"),
        ClickAction(id="L1", text_label=""),
        FillAction(id="I5", value="<sample_value>", text_label="code"),
        ClickAction(id="B3", text_label="Accept"),
    ]
    return _page(description=ACCESSIBLE_DESCRIPTION, actions=actions, states={}, **kwargs)


def test_accessible_names_without_names_in_the_observation_are_approximated() -> None:
    # an older server's observation: no `accessible_name`, so names come from the rendered page
    assert accessible_names(_accessible_page()) == {
        # the label text before a field, after a checkbox (notte's text_label is the name attribute)
        "I1": "Username or email address",
        "I2": "Keep me signed in",
        "I3": "country",
        # aria-label first; a submit input is its value; a multi-line button its whole text
        "I4": "Search the docs",
        "B1": "Sign in",
        "B2": "Sign in with a passkey",
        # an unnamed link is its destination
        "L1": "/help",
        # a long text is not a label: the placeholder is used
        "I5": "123456",
        "B3": "Accept",
    }


LABELS = """M1[:]<label>Username</label>
I1[:]<input type="text" name="username"></input>
I2[:]<input type="checkbox" name="remember"></input>
M2[:]<label>Remember me</label>
M3[:]<label>Stay hidden</label>
I3[:]<input type="text" name="code"></input>
L1[:]<a href="/help"></a>"""


def _labels_page(named: bool) -> ObservedPage:
    def name(value: str) -> str | None:
        return value if named else None

    actions: list[InteractionAction] = [
        ClickAction(id="M1", text_label="Username", accessible_name=name("Username")),
        FillAction(id="I1", value="<sample_value>", text_label="username", accessible_name=name("Username")),
        CheckAction(id="I2", value=True, text_label="remember", accessible_name=name("Remember me")),
        ClickAction(id="M2", text_label="Remember me", accessible_name=name("Remember me")),
        # the visible label of a hidden custom checkbox, right before an unrelated field
        ClickAction(id="M3", text_label="Stay hidden", accessible_name=name("Stay hidden")),
        FillAction(id="I3", value="<sample_value>", text_label="code", accessible_name=name("One-time code")),
        # unnamed in the observation: the approximation fills in
        ClickAction(id="L1", text_label=""),
    ]
    return _page(description=LABELS, actions=actions, states={})


def test_the_observations_accessible_names_label_the_elements() -> None:
    page = _labels_page(named=True)
    assert accessible_names(page) == {
        "I1": "Username",
        "I2": "Remember me",
        "M3": "Stay hidden",
        # the real name, not the label-like text next to it
        "I3": "One-time code",
        "L1": "/help",
    }
    # a `<label>` whose text is the name of the field next to it labels that field: neither offered nor
    # repeated. A label that names nothing offered (M3) stays, it may be the only way to toggle a control.
    assert label_elements(page) == {"M1", "M2"}
    space = build_act_space(page, labels="accessible")
    assert [e["index"] for e in space.elements] == ["I1", "I2", "M3", "I3", "L1"]
    assert not any(key in ("M1", "M2") for targets in space.targets.values() for key in targets)
    assert accessible_text(page).splitlines() == [
        "[I1] Username",
        "[I2] Remember me",
        "[M3] Stay hidden",
        "[I3] One-time code",
        "[L1] /help",
    ]
    criteria = act_questions(space, "sign in")["type_text_target"].criteria["I3"]
    assert criteria["element"] == "[I3] One-time code"
    # html mode keeps every element: the `<label>` markup says what it is
    assert {"M1", "M2"} <= {e["index"] for e in build_act_space(page, labels="html").elements}


def test_without_names_labels_stay_elements() -> None:
    # an older server: a label's text may be taken as the next field's name, so the label stays offered
    page = _labels_page(named=False)
    assert label_elements(page) == frozenset()
    names = accessible_names(page)
    assert names["I1"] == "Username" and names["I3"] == "Stay hidden" and names["M1"] == "Username"
    assert {"M1", "M2", "M3"} <= {e["index"] for e in build_act_space(page, labels="accessible").elements}


def test_accessible_mode_labels_elements_and_targets_without_html() -> None:
    space = build_act_space(_accessible_page(), labels="accessible")
    elements = {e["index"]: e for e in space.elements}
    assert elements["I1"]["label"] == "Username or email address" and elements["I1"]["role"] == "textbox"
    assert elements["I2"]["label"] == "Keep me signed in" and elements["I2"]["role"] == "checkbox"
    # the name is the element's text: no separate `text`
    assert all("text" not in e for e in space.elements)
    assert all("<" not in e["label"] for e in space.elements)
    criteria = act_questions(space, "sign in")["type_text_target"].criteria["I1"]
    assert criteria == {"element": "[I1] Username or email address", "current_value": "", "role": "textbox"}
    # roles and operations come from the HTML, whatever the labels
    html = build_act_space(_accessible_page())
    assert {k: set(v) for k, v in space.targets.items()} == {k: set(v) for k, v in html.targets.items()}
    assert elements["I1"]["operations"] == next(e for e in html.elements if e["index"] == "I1")["operations"]


def test_accessible_mode_keeps_live_state_and_select_options() -> None:
    space = build_act_space(_page(), labels="accessible")
    elements = {e["index"]: e for e in space.elements}
    assert elements["I1"]["label"] == "Sign in" and elements["I1"]["value"] == "jane@"
    assert elements["I3"]["options"][1] == {"index": "I3:2", "label": "France", "value": "fr"}
    criteria = act_questions(space, "sign in")["select_target"].criteria["I3:2"]
    assert criteria["element"] == "[I3:2] country → France" and criteria["current_value"] == "United States"


def test_accessible_text_is_visible_text_with_element_markers() -> None:
    text = accessible_text(_accessible_page())
    assert text.splitlines()[:4] == [
        "Sign in to Example",
        # a text that names the element next to it is not repeated as its own line
        "[I1] Username or email address",
        "[I2] Keep me signed in",
        "[I3] country",
    ]
    # a long text names nothing: it stays
    assert "A sentence that is far too long" in text
    assert "[B2] Sign in with a passkey" in text and "[L1] /help" in text
    # no markup, no page header; a dialog header says a modal is open
    assert "<" not in text and "[:]" not in text and "WebArea" not in text
    assert "Content of 'dialog' component with text 'Cookies'" in text
    assert page_state(_accessible_page(), "accessible").text == text
    assert page_state(_accessible_page(), "html").text == ACCESSIBLE_DESCRIPTION


def test_accessible_text_masks_names() -> None:
    page = _accessible_page()
    text = accessible_text(page, display_text=lambda s: s.replace("Sign in", "{{x}}"))
    assert "[B1] {{x}}" in text


def test_label_mode_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NOTTE_ACT_LABELS", raising=False)
    assert label_mode() == "accessible"
    monkeypatch.setenv("NOTTE_ACT_LABELS", "")
    assert label_mode() == "accessible"
    monkeypatch.setenv("NOTTE_ACT_LABELS", " HTML ")
    assert label_mode() == "html"
    monkeypatch.setenv("NOTTE_ACT_LABELS", "aria")
    with pytest.raises(ValueError, match="NOTTE_ACT_LABELS"):
        _ = label_mode()


def test_a_select_without_live_state_keeps_its_options_in_the_text() -> None:
    description = """_[:]Country
I1[:]<select name="country">Alpha
Beta</select>"""
    actions: list[InteractionAction] = [
        SelectDropdownOptionAction(id="I1", value="<sample_value>", text_label="country")
    ]
    stateless = _page(description=description, actions=actions, states={})
    assert accessible_text(stateless) == "[I1] Country (options: Alpha, Beta)"
    # with live state the options are SELECT targets: not repeated in the text
    state = ElementState(
        value="a",
        options=(SelectOption(value="a", label="Alpha", selected=True), SelectOption(value="b", label="Beta")),
    )
    local = _page(description=description, actions=actions, states={"I1": state})
    assert accessible_text(local) == "[I1] Country"


def test_a_variable_cut_by_the_browser_is_masked() -> None:
    history = ActHistory()
    token = "tok-" + "z" * 40
    history.privacy.remember({"token": token})
    # the browser cut the field value 10 characters into the token
    cut = "x" * 190 + token[:10]
    page = _page(states={"I1": ElementState(value=cut, value_truncated=True)})
    space = build_act_space(
        page, display_text=history.privacy.text, labels="accessible", display_cut=history.privacy.cut_text
    )
    value = next(e for e in space.elements if e["index"] == "I1")["value"]
    assert value == "x" * 190 + "{{token}}" and token[:10] not in value
    # an uncut value is masked as before, and ordinary text is left alone
    assert history.privacy.cut_text("plain") == "plain"


def test_past_the_cap_the_elements_in_view_are_offered_first() -> None:
    from notte_core.act.space import MAX_ELEMENTS

    actions: list[InteractionAction] = [
        ClickAction(id=f"B{i}", text_label=f"b{i}") for i in range(1, MAX_ELEMENTS + 51)
    ]
    description = "\n".join(f"{a.id}[:]<button>{a.text_label}</button>" for a in actions)
    # the last 10 buttons are in the viewport (the page is scrolled to its end)
    in_view = frozenset(a.id for a in actions[-10:])
    page = _page(description=description, actions=actions, states={}, in_view=in_view)
    offered = [e["index"] for e in build_act_space(page, labels="accessible").elements]
    assert len(offered) == MAX_ELEMENTS and in_view <= set(offered)
    # page order is kept: the first ones fill the rest
    assert offered[: MAX_ELEMENTS - 10] == [a.id for a in actions[: MAX_ELEMENTS - 10]]
    # under the cap, everything is offered
    small = _page(description=description, actions=actions[:20], states={})
    assert len(build_act_space(small, labels="accessible").elements) == 20


# an observation that describes disabled controls: without an id, with a `disabled` attribute
DISABLED_DESCRIPTION = """### Content of 'WebArea' component with text 'body content'
_[:]Name
_[:]<input disabled></input>
B1[:]<button>Enable</button>
_[:]<button disabled>Submit</button>
_[:]<input placeholder="City" name="city" disabled></input>
_[:]<button disabled>Save</button>
_[:]Email
I1[:]<input type="text" name="email"></input>"""


@pytest.mark.parametrize("named", [True, False])
def test_disabled_controls_are_shown_without_operations(named: bool) -> None:
    actions: list[InteractionAction] = [
        ClickAction(id="B1", text_label="Enable", accessible_name="Enable" if named else None),
        FillAction(id="I1", value="", text_label="email", accessible_name="Email" if named else None),
    ]
    page = _page(states={}, description=DISABLED_DESCRIPTION, actions=actions)

    assert accessible_text(page).splitlines() == [
        # an unnamed disabled field is shown by its role, after the text before it
        "Name",
        "textbox (disabled)",
        "[B1] Enable",
        "Submit (disabled)",
        "City (disabled)",
        "Save (disabled)",
        "[I1] Email",
    ]
    # offered: the enabled controls only
    assert [e["index"] for e in build_act_space(page, labels="accessible").elements] == ["B1", "I1"]
    # a disabled control does not name the field after it
    assert accessible_names(page)["I1"] == "Email"


def test_a_disabled_control_is_not_the_label_of_the_next_field() -> None:
    description = """### Content of 'WebArea' component with text 'body content'
_[:]<button disabled>Search</button>
I1[:]<input type="text" name="q"></input>"""
    page = _page(states={}, description=description, actions=[FillAction(id="I1", value="", text_label="q")])
    # without real names, the text before a field names it; a disabled button's markup does not
    assert accessible_names(page)["I1"] != "Search" and "<button" not in accessible_names(page)["I1"]
    assert accessible_text(page).splitlines() == ["Search (disabled)", f"[I1] {accessible_names(page)['I1']}"]


def test_a_dialog_hides_the_page_only_without_the_page_component() -> None:
    dialog = """### Content of 'dialog' component with text 'Cookies'
_[:]We use cookies
B1[:]<button>Accept all</button>"""
    assert covered_by_dialog(dialog)
    # the page itself, with or without its header, is not covered
    assert not covered_by_dialog(ACCESSIBLE_DESCRIPTION) and not covered_by_dialog(DESCRIPTION)
    page = _page(description=dialog, actions=[ClickAction(id="B1", text_label="Accept all")], states={})
    for labels in ("accessible", "html"):
        assert page_state(page, labels).text.splitlines()[0] == DIALOG_COVERS_PAGE


def _scrolled_page(description: str, actions: list[InteractionAction], scroll_y: int, **kwargs: Any) -> ObservedPage:
    """A page 20 viewports tall, scrolled to `scroll_y`."""
    viewport = ViewportData(
        scroll_x=0, scroll_y=scroll_y, viewport_width=1280, viewport_height=720, total_width=1280, total_height=14_400
    )
    return _page(description=description, actions=actions, states={}, viewport=viewport, **kwargs)


def _paragraphs(first: int, count: int) -> list[str]:
    return [f"_[:]Paragraph {i}: " + "lorem ipsum dolor sit amet " * 6 for i in range(first, first + count)]


@pytest.mark.parametrize("labels", ["accessible", "html"])
def test_page_text_says_what_is_below_the_viewport(labels: Any) -> None:
    # only the elements in the viewport are offered: a link further down is plain text
    description = "\n".join(
        ["L1[:]<a href='#a'>Top link</a>", *_paragraphs(0, 3), *_paragraphs(3, 40), "_[:]Bottom link"]
    )
    page = _scrolled_page(description, [ClickAction(id="L1", text_label="Top link")], scroll_y=0)
    text = page_state(page, labels).text
    assert [e["index"] for e in build_act_space(page, labels=labels).elements] == ["L1"]
    in_view, below = (
        text.index("--- in the viewport ---"),
        text.index("--- below the viewport: scroll down to reach ---"),
    )
    assert in_view < text.index("Top link") < below < text.index("Bottom link")
    assert "--- above the viewport ---" not in text


@pytest.mark.parametrize("labels", ["accessible", "html"])
def test_long_page_text_follows_the_scroll_position(labels: Any) -> None:
    from notte_core.act.space import MAX_PAGE_TEXT_LENGTH

    paragraphs = _paragraphs(0, 300)
    actions: list[InteractionAction] = [ClickAction(id="L1", text_label="Download the Q3 report")]
    bottom = "\n".join(["_[:]Annual review", *paragraphs, "L1[:]<a href='q3'>Download the Q3 report</a>"])
    top = "\n".join(["_[:]Annual review", *paragraphs, "_[:]Download the Q3 report"])

    at_top = page_state(_scrolled_page(top, [], scroll_y=0), labels).text
    middle = page_state(_scrolled_page(top, [], scroll_y=7_200), labels).text
    at_bottom = page_state(_scrolled_page(bottom, actions, scroll_y=13_680), labels).text
    for text in (at_top, middle, at_bottom):
        assert len(text) <= MAX_PAGE_TEXT_LENGTH
    assert "Annual review" in at_top and "Paragraph 150:" not in at_top
    # halfway down the page, the text is halfway down the page too
    assert "Annual review" not in middle and "Paragraph 150:" in middle
    assert middle.index("--- above the viewport ---") < middle.index("--- in the viewport ---")
    # at the bottom, the link in view and the text around it, not the top of the page
    assert "Annual review" not in at_bottom and "Download the Q3 report" in at_bottom
    assert at_bottom.startswith("...\n--- above the viewport ---")


def test_a_sticky_header_does_not_pull_the_page_text_to_the_top() -> None:
    # a header that stays in view (sticky) is at the top of the text, the content scrolled to at the bottom
    description = "\n".join(
        ["B1[:]<button>Main menu</button>", *_paragraphs(0, 300), "L1[:]<a href='#next'>Next chapter</a>"]
    )
    actions: list[InteractionAction] = [
        ClickAction(id="B1", text_label="Main menu"),
        ClickAction(id="L1", text_label="Next chapter"),
    ]
    text = page_state(_scrolled_page(description, actions, scroll_y=13_680), "accessible").text
    assert "[L1] Next chapter" in text and "Paragraph 299:" in text and "Paragraph 0:" not in text


def test_page_text_is_unmarked_when_it_is_all_in_view() -> None:
    page = _scrolled_page(DESCRIPTION, _actions(), scroll_y=0)
    assert page_state(page, "html").text == DESCRIPTION
    # and on a page that fits in the viewport
    assert page_state(_page(viewport=None), "html").text == DESCRIPTION


@pytest.mark.parametrize("labels", ["accessible", "html"])
def test_an_action_is_decided_on_the_text_in_view(labels: Any) -> None:
    # the decider is offered the elements in view: it reads the text in view, and that there is more
    paragraphs = _paragraphs(0, 300)
    description = "\n".join(["_[:]Annual review", *paragraphs, "_[:]Download the Q3 report"])
    top = page_state(_scrolled_page(description, [], scroll_y=0), labels, viewport_only=True).text
    middle = page_state(_scrolled_page(description, [], scroll_y=7_200), labels, viewport_only=True).text
    assert "Annual review" in top.splitlines()[0] and "Paragraph 150:" not in top
    assert top.endswith("characters of page text below the viewport not shown: scroll down to read them)")
    assert middle.startswith("(page text above the viewport not shown: scroll up to read it)")
    assert "Paragraph 150:" in middle and "Annual review" not in middle and "Download the Q3 report" not in middle
    assert len(middle) < len("\n".join(paragraphs)) / 10

    near = "\n".join(["L1[:]<a href='#a'>Top link</a>", *_paragraphs(0, 40), "_[:]Bottom link"])
    page = _scrolled_page(near, [ClickAction(id="L1", text_label="Top link")], scroll_y=0)
    text = page_state(page, labels, viewport_only=True).text
    assert "Top link" in text and "Bottom link" not in text


def test_disabled_controls_and_the_dialog_line_compose_with_the_viewport_text() -> None:
    filler = "\n".join(f"_[:]Paragraph {i}: " + "lorem ipsum dolor sit amet " * 8 for i in range(60))
    description = f"""### Content of 'WebArea' component with text 'body content'
{filler}
_[:]Shipping
B1[:]<button>Edit address</button>
_[:]<button disabled>Pay now</button>
I1[:]<input type="text" name="coupon"></input>"""
    actions: list[InteractionAction] = [
        ClickAction(id="B1", text_label="Edit address", accessible_name="Edit address"),
        FillAction(id="I1", value="", text_label="coupon", accessible_name="Coupon"),
    ]
    page = _scrolled_page(description, actions, scroll_y=13_680, in_view=frozenset({"B1", "I1"}))
    # the decision text: the viewport only, with the disabled control in it
    text = page_state(page, "accessible", viewport_only=True).text.splitlines()
    assert text[-4:] == ["Shipping", "[B1] Edit address", "Pay now (disabled)", "[I1] Coupon"]
    assert not any(line.startswith("Paragraph 1:") for line in text)

    # a dialog over the page: the dialog line first, whatever part of the text is shown
    dialog = """### Content of 'dialog' component with text 'Confirm'
_[:]Are you sure?
_[:]<button disabled>Confirm</button>
B1[:]<button>Cancel</button>"""
    page = _scrolled_page(dialog, [ClickAction(id="B1", text_label="Cancel", accessible_name="Cancel")], 13_680)
    for labels in ("accessible", "html"):
        lines = page_state(page, labels, viewport_only=True).text.splitlines()
        assert lines[0] == DIALOG_COVERS_PAGE
    assert "Confirm (disabled)" in page_state(page, "accessible", viewport_only=True).text


def test_unnamed_checkboxes_are_named_by_the_text_next_to_them() -> None:
    # a list whose checkboxes have no accessible name (the item text is not their label)
    description = """### Content of 'WebArea' component with text 'body content'
_[:]todos
I1[:]<input type="text" name="new"></input>
B1[:]<input type="checkbox"></input>
_[:]buy milk
B2[:]<button>Delete</button>
B3[:]<input type="checkbox"></input>
_[:]walk the dog"""
    actions: list[InteractionAction] = [
        FillAction(id="I1", value="", text_label="new", accessible_name="New todo"),
        CheckAction(id="B1", value=True, text_label=""),
        ClickAction(id="B2", text_label="Delete", accessible_name="Delete"),
        CheckAction(id="B3", value=True, text_label=""),
    ]
    page = _page(states={}, description=description, actions=actions)
    names = accessible_names(page)
    assert names["B1"] == "buy milk" and names["B3"] == "walk the dog"
    # the field is not named by the heading before it
    assert names["I1"] == "New todo"
    assert accessible_text(page).splitlines() == [
        "todos",
        "[I1] New todo",
        "[B1] buy milk",
        "[B2] Delete",
        "[B3] walk the dog",
    ]


def test_a_read_only_combobox_from_the_signatures_is_typed_by_option_label() -> None:
    from dataclasses import replace

    from notte_core.act.freshness import Signatures

    description = """### Content of 'WebArea' component with text 'body content'
_[:]Country
I1[:]<input role="combobox"></input>"""
    # a combobox: a select action on an element that is not a `<select>`
    action = SelectDropdownOptionAction(id="I1", value="<sample_value>", text_label="", accessible_name="Country")
    page = _page(states={}, description=description, actions=[action])
    readonly = _signature("INPUT", "", value="")
    readonly[12] = True
    signatures = Signatures({"url": page.url, "elements": {"I1": readonly}})
    assert signatures.readonly() == {"I1"}

    def kind(page: ObservedPage) -> Any:
        target = build_act_space(page, labels="accessible").targets["TYPE_TEXT"]["I1"]
        return type(target_action(target, "France")).__name__

    # the rendered page does not show `readonly`: without the signatures the input is filled
    assert kind(page) == "FillAction"
    assert kind(replace(page, readonly=signatures.readonly())) == "SelectDropdownOptionAction"


COOKIE_DIALOG = """### Content of 'dialog' component with text ''
_[:]We value your privacy
_[:]We use cookies to improve your experience.
B1[:]<button type="button">Accept all</button>
B2[:]<button type="button">Reject all</button>
I1[:]<input type="checkbox" name="analytics"></input>
_[:]Analytics cookies
I2[:]<input type="text" name="q" role="combobox"></input>"""


def test_closing_a_dialog_over_the_page_is_an_operation_of_its_own() -> None:
    actions: list[InteractionAction] = [
        ClickAction(id="B1", text_label="Accept all", accessible_name="Accept all"),
        ClickAction(id="B2", text_label="Reject all", accessible_name="Reject all"),
        CheckAction(id="I1", value=True, text_label="analytics", accessible_name="Analytics cookies"),
        SelectDropdownOptionAction(id="I2", value="<sample_value>", text_label="", accessible_name="Search"),
    ]
    page = _page(states={}, description=COOKIE_DIALOG, actions=actions)
    space = build_act_space(page, labels="accessible")
    # the dialog's buttons close it; a toggle or a field inside it (a search box) does not
    assert set(space.targets["CLOSE_DIALOG"]) == {"B1", "B2"}
    assert "CLOSE_DIALOG" in space.operations
    questions = act_questions(space, "Open the Pricing page")
    assert set(questions["close_dialog_target"].criteria) == {"B1", "B2"}
    elements = {e["index"]: e for e in space.elements}
    assert (
        elements["B1"]["operations"] == ["CLICK", "CLOSE_DIALOG"] and "CLOSE_DIALOG" not in elements["I1"]["operations"]
    )

    # answered like any target operation, executed as a click on the chosen button
    answers = Answers(
        answers={
            "operation": Answer(
                choice="CLOSE_DIALOG", probabilities=_spread(space.operations, "CLOSE_DIALOG"), confidence=0.9
            ),
            "close_dialog_target": Answer(choice="B2", probabilities={"B1": 0.2, "B2": 0.8}, confidence=0.8),
        },
        model="fake",
    )
    decision = interpret(answers, space)
    assert decision.target is not None
    action = target_action(decision.target, None)
    assert isinstance(action, ClickAction) and action.id == "B2"


def test_a_page_without_a_dialog_has_no_close_operation() -> None:
    space = build_act_space(_page(), labels="accessible")
    assert "CLOSE_DIALOG" not in space.operations and "CLOSE_DIALOG" not in space.targets


def _spread(keys: Any, choice: str) -> dict[str, float]:
    rest = 0.1 / (len(keys) - 1)
    return {k: 0.9 if k == choice else rest for k in keys}


def test_field_context_reads_the_text_before_a_field() -> None:
    from notte_core.act.space import field_context

    description = """_[:]State and City
_[:]Select State
I1[:]<select>A
B</select>
_[:]Select City
I2[:]<input type="text" role="combobox" placeholder="Type a city"></input>"""
    actions: list[InteractionAction] = [
        SelectDropdownOptionAction(id="I1", value="<sample_value>", text_label="A B", accessible_name="State"),
        FillAction(id="I2", value="<sample_value>", text_label="", accessible_name=""),
    ]
    page = _page(description=description, actions=actions, states={})
    assert field_context(page, "I1", "accessible", exclude="State") == {"nearby": "State and City / Select State"}
    # the unnamed combobox is named by the text before it, so that text is its label, not nearby text
    assert accessible_names(page)["I2"] == "Select City"
    assert field_context(page, "I2", "accessible", exclude="Select City") == {"placeholder": "Type a city"}
    # the rendered page: a select's option lines are not text before the next field
    assert field_context(page, "I2", "html", exclude="combobox") == {
        "placeholder": "Type a city",
        "nearby": "Select City",
    }


def test_an_empty_suggestion_list_is_not_shown() -> None:
    # a search box's popup after typing a query it has no suggestions for: an empty listbox, no option after it
    description = """### Content of 'dialog' component with text 'Quick search'
_[:]Quick search
I1[:]<input value="pallets/flask" role="combobox" aria_label="Search or jump to" aria_expanded="false"></input>
I2[:]<ul role="listbox" aria_label="Search suggestions"></ul>
L1[:]<a href="/tips">Search syntax tips</a>
I3[:]<ul role="listbox" aria_label="Recent"></ul>"""
    actions: list[InteractionAction] = [
        SelectDropdownOptionAction(id="I1", value="<sample_value>", accessible_name="Search or jump to"),
        FillAction(id="I2", value="<sample_value>", text_label="", accessible_name="Search suggestions"),
        ClickAction(id="L1", text_label="Search syntax tips", accessible_name="Search syntax tips"),
        FillAction(id="I3", value="<sample_value>", text_label="", accessible_name="Recent"),
    ]
    page = _page(description=description, actions=actions, states={"I1": ElementState(value="pallets/flask")})
    for labels in ("accessible", "html"):
        space = build_act_space(page, labels=labels)
        assert [e["index"] for e in space.elements] == ["I1", "L1"]
        text = page_state(page, labels).text
        assert "Search suggestions" not in text and "Recent" not in text and "Search syntax tips" in text

    # with its suggestions (options right after it), the list is shown
    listed = description.replace("\nL1[:]", '\nO1[:]<li role="option">pallets/flask</li>\nL1[:]')
    actions.append(SelectDropdownOptionAction(id="O1", value="<sample_value>", accessible_name="pallets/flask"))
    page = _page(description=listed, actions=actions, states={})
    elements = [e["index"] for e in build_act_space(page, labels="accessible").elements]
    assert "I2" in elements and "O1" in elements and "I3" not in elements
    assert "[I2] Search suggestions" in accessible_text(page)


def test_typing_changed_the_page_beyond_the_field() -> None:
    from notte_core.act.space import changed_beyond, find_field

    def issues(query: str, results: list[str]) -> ObservedPage:
        # the query is also rendered next to the field (a highlighted copy, spaced differently)
        lines = [
            "_[:]Search issues",
            f"_[:]{' : '.join(query.split(':'))}",
            'I1[:]<input aria_label="Search issues"></input>',
        ]
        lines += [f'L{i}[:]<a href="/{i}">{r}</a>' for i, r in enumerate(results, 1)]
        actions: list[InteractionAction] = [FillAction(id="I1", value="<sample_value>", text_label="Search issues")]
        actions += [ClickAction(id=f"L{i}", text_label=r) for i, r in enumerate(results, 1)]
        return _page(description="\n".join(lines), actions=actions, states={"I1": ElementState(value=query)})

    before = issues("is:open", ["Crash on start", "Typo in docs"])
    values = ["is:open label:bug", "is:open"]
    # only the copy of the query changed: the query is typed, not applied
    assert not changed_beyond(before, issues("is:open label:bug", ["Crash on start", "Typo in docs"]), "I1", values)
    # a result is gone: the field filtered the page as it was typed in
    assert changed_beyond(before, issues("is:open label:bug", ["Crash on start"]), "I1", values)
    assert find_field(before, "Search issues", "is:open") == "I1"
    assert find_field(before, "Search issues", "is:closed") is None


def test_a_protected_value_with_a_line_break_is_masked_across_lines() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember({"note": "private-first\nprivate-second"})
    # shown back by the page as two rendered lines, or with the break collapsed to a space
    description = """### Content of 'WebArea' component with text 'body content'
_[:]Your note
_[:]private-first
_[:]private-second
I1[:]<input type="text" name="q"></input>"""
    page = _page(states={}, description=description, actions=[FillAction(id="I1", value="", text_label="q")])
    masked = privacy.page(page)
    assert "private-first" not in masked.description and "private-second" not in masked.description
    assert "{{note}}" in masked.description and "I1[:]" in masked.description
    for labels in ("accessible", "html"):
        text = page_state(masked, labels, privacy.text).text
        assert "private-first" not in text and "private-second" not in text
    assert privacy.text("Note: private-first private-second.") == "Note: {{note}}."
    assert privacy.payload({"recent": ["private-first\nprivate-second"]}) == {"recent": ["{{note}}"]}


def test_a_protected_value_with_repeated_spaces_is_masked_as_the_page_collapses_it() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember({"note": "private-first  private-second", "code": "\tprivate-code "})
    # accessible names collapse and trim whitespace
    assert privacy.text("Send private-first private-second") == "Send {{note}}"
    assert privacy.text("Code: private-code.") == "Code: {{code}}."
    assert privacy.text("private-first  private-second") == "{{note}}"


def test_controls_outside_the_viewport_read_as_what_they_are_and_where() -> None:
    # long enough to scroll, short enough not to be cut (`MAX_PAGE_TEXT_LENGTH`)
    filler = "\n".join(f"_[:]Paragraph {i}: " + "lorem ipsum dolor sit amet " * 8 for i in range(30))
    description = f"""### Content of 'WebArea' component with text 'body content'
_[:]<a>Top of page</a>
L1[:]<a href="#a">Contents</a>
{filler}
_[:]See also
_[:]<a>Bletchley Park</a>
_[:]<button>Subscribe</button>
_[:]<input type="email" placeholder="Email"></input>
_[:]Name
I2[:]<input type="text" name="name"></input>"""
    actions: list[InteractionAction] = [
        ClickAction(id="L1", text_label="Contents", accessible_name="Contents"),
        FillAction(id="I2", value="", text_label="name", accessible_name=""),
    ]
    page = _scrolled_page(description, actions, scroll_y=720, in_view=frozenset({"L1"}))
    # choose() / check(): the whole page, each off-screen control by name, role and position
    text = page_state(page, "accessible").text.splitlines()
    assert "Top of page (link, above the viewport)" in text
    assert "Bletchley Park (link, below the viewport)" in text
    assert "Subscribe (button, below the viewport)" in text and "Email (textbox, below the viewport)" in text
    # act(): not in the decision text in view, and never offered
    decision = page_state(page, "accessible", viewport_only=True).text
    assert "Bletchley Park" not in decision
    assert [e["index"] for e in build_act_space(page, labels="accessible").elements] == ["L1", "I2"]
    # an off-screen control is not the label of the field after it
    assert accessible_names(page)["I2"] == "Name"
    assert "Bletchley Park (link, not in view: scroll to reach it)" in accessible_text(page)


def test_checkboxes_and_fields_outside_the_viewport_keep_their_name_and_state() -> None:
    # the observation names no field, checkbox or radio outside the viewport (their label is the text next to them),
    # and renders `checked` and a field's `value` as it does `disabled`
    description = """### Content of 'WebArea' component with text 'body content'
L1[:]<a href="#a">Contents</a>
_[:]Which checkboxes are checked?
_[:]<input type="checkbox"></input>
_[:]Checkbox 1
_[:]<input type="checkbox" checked></input>
_[:]Checkbox 2
_[:]<input type="radio" value="blue" checked></input>
_[:]Blue
_[:]Contact Name
_[:]<input value="dodo"></input>
_[:]<input type="checkbox" disabled checked></input>
_[:]Locked"""
    actions: list[InteractionAction] = [ClickAction(id="L1", text_label="Contents", accessible_name="Contents")]
    page = _scrolled_page(description, actions, scroll_y=0, in_view=frozenset({"L1"}))
    text = accessible_text(page).splitlines()
    assert text == [
        "[L1] Contents",
        "Which checkboxes are checked?",
        # named by the label after it, which is not repeated
        "Checkbox 1 (checkbox, not in view: scroll to reach it)",
        "Checkbox 2 (checkbox, checked, not in view: scroll to reach it)",
        # a radio's value is what it sends, not its name
        "Blue (radio, checked, not in view: scroll to reach it)",
        # a field is named by the text before it; its value is its value
        "Contact Name (textbox, value: dodo, not in view: scroll to reach it)",
        "checkbox (disabled, checked)",
        "Locked",
    ]


def test_buttons_outside_the_viewport_keep_their_pressed_selected_and_expanded_state() -> None:
    # the observation renders `pressed`, `selected` and `expanded` on a control without an id as it does `checked`
    description = """### Content of 'WebArea' component with text 'body content'
L1[:]<a href="#a">Contents</a>
_[:]<button pressed>Bold</button>
_[:]<button>Italic</button>
_[:]<button role="tab" selected>Details</button>
_[:]<button expanded>Menu</button>
_[:]<button disabled pressed>Locked</button>"""
    actions: list[InteractionAction] = [ClickAction(id="L1", text_label="Contents", accessible_name="Contents")]
    page = _scrolled_page(description, actions, scroll_y=0, in_view=frozenset({"L1"}))
    assert accessible_text(page).splitlines() == [
        "[L1] Contents",
        "Bold (button, pressed, not in view: scroll to reach it)",
        "Italic (button, not in view: scroll to reach it)",
        "Details (tab, selected, not in view: scroll to reach it)",
        "Menu (button, expanded, not in view: scroll to reach it)",
        "Locked (disabled, pressed)",
    ]


@pytest.mark.parametrize("expanded", ["true", "false"])
def test_disabled_expanded_state_uses_the_rendered_aria_attribute(expanded: str) -> None:
    description = f'_[:]<button aria_expanded="{expanded}" value="pressed" disabled>Menu</button>'
    page = _page(description=description, actions=[], states={})
    assert accessible_text(page) == ("Menu (disabled, expanded)" if expanded == "true" else "Menu (disabled)")


SAME_NAMES = """_[:]Desk lamp
B1[:]<button>Add to cart</button>
_[:]LED bulb
B2[:]<button>Add to cart</button>"""


def _same_names_page(**kwargs: Any) -> ObservedPage:
    actions: list[InteractionAction] = [
        ClickAction(id="B1", text_label="Add to cart", accessible_name="Add to cart"),
        ClickAction(id="B2", text_label="Add to cart", accessible_name="Add to cart"),
    ]
    return _page(states={}, description=SAME_NAMES, actions=actions, **kwargs)


def test_a_changed_page_is_read_again() -> None:
    from dataclasses import replace

    from notte_core.act.space import shown_contexts

    page = _same_names_page()
    assert [e.get("context") for e in build_act_space(page, labels="accessible").elements] == [None, None]
    assert shown_contexts(page) == frozenset()
    # the same page with the titles around its elements: its names and contexts are read again, not reused
    titled = replace(page, contexts={"B1": "Desk lamp", "B2": "Complete with › LED bulb"})
    contexts = [e.get("context") for e in build_act_space(titled, labels="accessible").elements]
    assert contexts == ["Desk lamp", "Complete with › LED bulb"]
    assert shown_contexts(titled) == {"B1", "B2"}
    assert "[B2] Add to cart (in: Complete with › LED bulb)" in page_state(titled, "accessible").text
    # another description: other names
    renamed = replace(
        page,
        description=SAME_NAMES.replace("<button>Add to cart</button>", "<button>Buy</button>", 1),
        actions=[ClickAction(id="B1", text_label="Buy", accessible_name="Buy"), *page.actions[1:]],
    )
    assert accessible_names(renamed) == {"B1": "Buy", "B2": "Add to cart"}
    assert shown_contexts(replace(renamed, contexts=titled.contexts)) == frozenset()
    # the first page reads as it did
    assert accessible_names(page) == {"B1": "Add to cart", "B2": "Add to cart"}
    assert shown_contexts(page) == frozenset()


def test_what_a_caller_does_with_a_pages_names_does_not_change_them() -> None:
    page = _same_names_page()
    names = accessible_names(page)
    names["B1"] = "changed"
    lines = description_lines(page.description)
    lines.clear()
    assert accessible_names(page)["B1"] == "Add to cart"
    assert description_lines(page.description) == {
        "B1": "<button>Add to cart</button>",
        "B2": "<button>Add to cart</button>",
    }
    assert "[B1] Add to cart" in accessible_text(page)


def test_masking_follows_the_values_protected_since_the_last_call() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    assert privacy.text("Lisbon to Tokyo") == "Lisbon to Tokyo"
    privacy.remember({"city": "Lisbon"})
    assert privacy.text("Lisbon to Tokyo") == "{{city}} to Tokyo"
    privacy.remember({"destination": "Tokyo"})
    assert privacy.text("Lisbon to Tokyo") == "{{city}} to {{destination}}"
    privacy.remember({"note": "first line\nsecond line"})
    assert privacy.text("Note: first line second line") == "Note: {{note}}"
    # a value now masked by another placeholder
    privacy.replacements["first line\nsecond line"] = "{{memo}}"
    assert privacy.text("Note: first line second line") == "Note: {{memo}}"
    privacy.replacements.clear()
    assert privacy.text("Lisbon to Tokyo") == "Lisbon to Tokyo"


def test_a_page_with_nothing_to_mask_is_read_as_it_is() -> None:
    from notte_core.act.privacy import ActPrivacy

    page = _page()
    privacy = ActPrivacy()
    assert privacy.page(page) is page
    # a protected value the page does not show
    privacy.remember({"city": "Lisbon"})
    assert privacy.page(page) is page
    assert "[B1] Sign in" in accessible_text(page)
    # one it shows: a masked copy, read on its own
    privacy.remember({"action": "Sign in"})
    masked = privacy.page(page)
    assert masked is not page and "{{action}}" in masked.description
    assert "Sign in" not in accessible_text(masked)
    assert "[B1] Sign in" in accessible_text(page)


def test_a_target_covered_since_the_observation_is_not_fresh() -> None:
    from notte_core.act.freshness import Signatures

    def read(covered: bool | None) -> Signatures:
        return Signatures({"url": "https://a.test/", "elements": {"L1": ["A", "Economy"]}, "covered": {"L1": covered}})

    # a dialog came over the link since the observation
    assert not read(False).matches(read(True), "L1")
    # always under something (a hidden file input under its label), or out of the viewport: unchanged
    assert read(True).matches(read(True), "L1")
    assert read(None).matches(read(True), "L1")
    assert read(False).matches(read(None), "L1")
    # uncovered since: the decider saw the page as it is now
    assert read(True).matches(read(False), "L1")


def test_a_target_covered_when_the_baseline_was_read_needs_a_new_observation() -> None:
    from notte_core.act.freshness import Signatures

    # a wall that came between the observation and the baseline read: the page the decider saw has no dialog
    page = _page()
    covered = Signatures(
        {"url": page.url, "elements": {"B1": _signature("BUTTON", "SIGN IN")}, "covered": {"B1": True}}
    )
    assert not covered.consistent(page, "B1")
    uncovered = Signatures(
        {"url": page.url, "elements": {"B1": _signature("BUTTON", "SIGN IN")}, "covered": {"B1": False}}
    )
    assert uncovered.consistent(page, "B1")


def test_enter_is_not_fresh_once_a_dialog_covers_the_focus() -> None:
    from notte_core.act.freshness import Signatures

    def read(covered: bool | None) -> Signatures:
        return Signatures({"url": "https://a.test/", "elements": {}, "focus": "INPUT:f1", "focus_covered": covered})

    assert not read(False).matches(read(True), None, focus=True)
    assert read(True).matches(read(True), None, focus=True) and read(None).matches(read(True), None, focus=True)
    # covered when read, while the page the decider saw had no dialog: a new observation tells
    assert not read(True).focus_consistent(_page()) and read(False).focus_consistent(_page())


LISTBOX_DESCRIPTION = """_[:]Size
B1[:]<button>Size guide</button>
I1[:]<ul role="listbox"></ul>
O1[:]<li role="option">S</li>
O2[:]<li role="option">M</li>
_[:]Fit
I2[:]<input type="text" name="note"></input>
I3[:]<ul role="listbox"></ul>
O3[:]<li role="option">Regular</li>
_[:]A sentence about the colours, much too long to be the label of a list
I4[:]<ul role="listbox"></ul>
O4[:]<li role="option">Red</li>"""


def test_an_unnamed_listbox_is_named_by_the_short_text_before_it() -> None:
    actions = [
        ClickAction(id="B1", text_label="Size guide"),
        FillAction(id="I1", value="<sample_value>", text_label=""),
        ClickAction(id="O1", text_label="S"),
        ClickAction(id="O2", text_label="M"),
        FillAction(id="I2", value="<sample_value>", text_label="note", accessible_name="Note"),
        FillAction(id="I3", value="<sample_value>", text_label=""),
        ClickAction(id="O3", text_label="Regular"),
        FillAction(id="I4", value="<sample_value>", text_label=""),
        ClickAction(id="O4", text_label="Red"),
    ]
    page = _page({}, description=LISTBOX_DESCRIPTION, actions=actions)
    names = accessible_names(page)
    # past the "Size guide" button
    assert names["I1"] == "Size"
    text = accessible_text(page).splitlines()
    # the label is not repeated as a line of its own
    assert "[I1] Size" in text and "Size" not in text
    # not past a field, whose label the text is; not a sentence
    assert names["I3"] == "listbox"
    assert names["I4"] == "listbox"


@pytest.mark.parametrize(
    "barrier",
    [
        # a disabled field (rendered without an id): the text before it is its label
        '_[:]<select disabled name="colour"><option>Red</option></select>',
        # text too long to be the label of the list, nearer than the short one
        "_[:]Free shipping on every order over fifty euros, returns within thirty days",
        # a checkbox or a tab, which get B ids like buttons: the text before it is its own
        'B1[:]<div role="checkbox" aria-checked="false">Gift wrap</div>',
        'B1[:]<input type="checkbox" name="gift"></input>',
        'B1[:]<button role="tab">Details</button>',
    ],
    ids=["disabled field", "long text", "aria checkbox", "checkbox input", "tab"],
)
def test_an_unnamed_listbox_is_not_named_past_a_barrier(barrier: str) -> None:
    description = f'_[:]Colour\n{barrier}\nI1[:]<ul role="listbox"></ul>\nO1[:]<li role="option">S</li>'
    actions = [
        FillAction(id="I1", value="<sample_value>", text_label=""),
        ClickAction(id="O1", text_label="S", accessible_name="S"),
    ]
    if barrier.startswith("B1"):
        actions.append(ClickAction(id="B1", text_label="", accessible_name="Gift wrap"))
    assert accessible_names(_page({}, description=description, actions=actions))["I1"] == "listbox"


def test_an_unnamed_listbox_is_named_without_the_observations_names() -> None:
    # an older server sends no accessible names: the names are approximated, and the list still gets its label
    description = '_[:]Size\nI1[:]<ul role="listbox"></ul>\nO1[:]<li role="option">S</li>'
    actions = [FillAction(id="I1", value="<sample_value>", text_label=""), ClickAction(id="O1", text_label="S")]
    assert accessible_names(_page({}, description=description, actions=actions))["I1"] == "Size"


def test_the_label_of_a_listbox_stays_text_of_the_page() -> None:
    field = FillAction(id="I2", value="<sample_value>", text_label="note", accessible_name="Note")
    listbox = FillAction(id="I1", value="<sample_value>", text_label="")
    note = 'I2[:]<input type="text" name="note"></input>'
    # a list with nothing to choose is not shown: the text before it stays a line of the page
    empty = _page({}, description=f'{note}\n_[:]Size\nI1[:]<ul role="listbox"></ul>', actions=[field, listbox])
    assert "Size" in accessible_text(empty).splitlines()
    # options showing up under it name the list by the text, which is not gone from the page
    description = f'{note}\n_[:]Size\nI1[:]<ul role="listbox"></ul>\nO1[:]<li role="option">S</li>'
    shown = _page({}, description=description, actions=[field, listbox, ClickAction(id="O1", text_label="S")])
    assert accessible_names(shown)["I1"] == "Size"
    assert not changed_beyond(empty, shown, "I2", ["x"])


def test_a_vault_secret_the_page_shows_reformatted_outside_a_field_is_not_shown() -> None:
    """The page can repeat a secret the vault typed in its own text, title or URL, in groups or full-width digits:
    it is masked there as a whole word, as in a field's value."""
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember_secrets({"4111111111114111": "{{card_number}}", "8472": "{{pin}}"})
    # caller variables keep their exact matching
    privacy.remember({"zip": "94107"})
    description = (
        "_[:]Card 4111 1111 1111 4111\n"
        'L1[:]<a title="Card ４１１１-１１１１-１１１１-４１１１">Edit</a>\n'
        "_[:]PIN 8472, zip 9410 7"
    )
    page = _page(
        {},
        description=description,
        url="https://shop.test/review?card=4111-1111-1111-4111",
        title="Review 4111 1111 1111 4111",
    )
    shown = privacy.page(page)
    assert shown.description == (
        '_[:]Card {{card_number}}\nL1[:]<a title="Card {{card_number}}">Edit</a>\n_[:]PIN {{pin}}, zip 9410 7'
    )
    assert shown.url == "https://shop.test/review?card={{card_number}}"
    assert shown.title == "Review {{card_number}}"
    assert privacy.shown("Paid with 4111-1111-1111-4111.") == "Paid with {{card_number}}."
    # a value act typed is compared on its exact spellings (`readback`): the page's format of it stays as it is
    assert privacy.text("4111 1111 1111 4111") == "4111 1111 1111 4111"


def test_shown_text_keeps_protected_literals_placeholders_and_structure_whole() -> None:
    """A vault secret matched in what the page shows never cuts into a longer protected literal (a caller's email
    holding the vault username), a placeholder already there or what says what an element is."""
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember({"email": "alice@private.example"})
    vault = {"alice": "{{username}}", "card-number": "{{password}}", "check-box": "{{otp}}", "Web-Area": "{{pin}}"}
    privacy.remember_secrets(vault)  # pragma: allowlist secret
    assert privacy.shown("Signed in as alice@private.example, alice") == "Signed in as {{email}}, {{username}}"
    assert privacy.shown("Pay with {{card_number}}") == "Pay with {{card_number}}"
    line = '<input type="checkbox" title="check box" checked></input>'
    assert privacy.shown(line, description=True) == '<input type="checkbox" title="{{otp}}" checked></input>'
    header = "### Content of 'WebArea' component with text 'Web Area'"
    assert privacy.shown(header, description=True) == "### Content of 'WebArea' component with text '{{pin}}'"
    # plain text holds no structure (a dialog message), and a caller value with a line break shown with a space is
    # masked whole
    privacy.remember_secrets({"4111111111114111": "{{card_number}}"})
    assert privacy.shown('Card role="4111 1111 1111 4111"') == 'Card role="{{card_number}}"'
    assert privacy.shown('Card <b role="4111 1111 1111 4111">') == 'Card <b role="{{card_number}}">'
    privacy.remember({"account": "aliceuser\nprivate.example"})
    privacy.remember_secrets({"alice-user": "{{login}}"})
    assert privacy.shown("Account aliceuser private.example") == "Account {{account}}"
    # in a page description: a caller value over two lines is masked whole, a wider vault match wins over a caller
    # value inside it, the action ids stay, and a `<` inside an attribute value leaves the tag's structure known
    privacy.remember({"spaced": "bob  user"})
    privacy.remember_secrets({"bob-user-private": "{{secret}}"})
    lines = "_[:]Login: aliceuser\n_[:]private.example\nI1[:]<a>bob  user private</a>"
    lines += '\nI2[:]<button type="checkbox" title="a < b">check box</button>'
    page = _page({}, description=lines)
    assert privacy.page(page).description == (
        "_[:]Login: {{account}}\nI1[:]<a>{{secret}}</a>"
        + '\nI2[:]<button type="checkbox" title="a < b">{{otp}}</button>'
    )
    # a caller value over a line break keeps the next line's action id; a vault secret reaching into an attribute's
    # name does not hide a shorter one in its value
    privacy.remember({"pair": "carol\nsmith"})
    privacy.remember_secrets(
        {"card-number": "{{password}}", "title-card-number": "{{long}}", "card-number-Pay": "{{longer}}"}
    )
    assert privacy.shown("_[:]carol\nL12[:]smith x", description=True) == "_[:]{{pair}}\nL12[:]{{pair}} x"
    shown_line = privacy.shown('_[:]<a title="card number">Pay</a>', description=True)
    assert shown_line == '_[:]<a title="{{password}}">Pay</a>'
    # a vault placeholder the browser already wrote is never read as another secret (`John Doe` as `JohnDoe`)
    privacy.remember_secrets({"Alice Smith": "John Doe", "JohnDoe": "cooljohnny1567"})
    assert privacy.shown("_[:]Holder John Doe", description=True) == "_[:]Holder John Doe"
    # raw text (a title, a dialog message) holds no placeholder the browser wrote: `John Doe` there is the username
    assert privacy.shown("User John Doe") == "User cooljohnny1567"
    # an exact protected value is masked in the structure too (text the page shows can look like markup)
    assert (
        privacy.shown('_[:]<input type="alice" role="check-box">', description=True)
        == '_[:]<input type="{{username}}" role="{{otp}}">'
    )


def test_a_vault_secret_in_the_titles_around_an_element_is_not_shown() -> None:
    """The titles an element is shown under are read from the page's DOM: a heading repeating a card number in groups
    is masked there too, in the element and its criteria."""
    from dataclasses import replace

    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember_secrets({"4111111111114111": "{{card_number}}"})
    page = replace(_same_names_page(), contexts={"B1": "Card 4111 1111 1111 4111", "B2": "Shipping"})
    space = build_act_space(page, labels="accessible", display_text=privacy.text, display_context=privacy.shown)
    assert [e.get("context") for e in space.elements] == ["Card {{card_number}}", "Shipping"]
    assert "4111" not in repr(space.targets)
    assert "4111" not in page_state(privacy.page(page), "accessible", privacy.shown_masked).text


def test_page_state_keeps_the_vault_placeholders_the_browser_wrote() -> None:
    """A button the browser masked (`Alice Smith` shown as the cardholder placeholder `John Doe`) keeps that name in
    the model's page text, though `John Doe` also spells another vault secret (`JohnDoe`)."""
    from dataclasses import replace

    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember_secrets({"Alice Smith": "John Doe", "JohnDoe": "cooljohnny1567"})
    actions: list[InteractionAction] = [
        ClickAction(id="B1", text_label="John Doe", accessible_name="John Doe"),
        ClickAction(id="B2", text_label="Edit", accessible_name="Edit"),
        ClickAction(id="B3", text_label="Edit", accessible_name="Edit"),
    ]
    description = "B1[:]<button>John Doe</button>\nB2[:]<button>Edit</button>\nB3[:]<button>Edit</button>"
    contexts = {"B2": "User John Doe", "B3": "Shipping"}
    page = replace(_page({}, description=description, actions=actions), contexts=contexts)
    text = page_state(privacy.page(page), "accessible", privacy.shown_masked).text
    # the masked name stays; the raw context (the username, reformatted) is masked in full
    assert "John Doe" in text and "cooljohnny1567" in text and "User John Doe" not in text, text


def test_a_vault_secret_typed_one_digit_per_field_is_not_shown() -> None:
    from notte_core.act.privacy import ActPrivacy

    code = "482913"
    privacy = ActPrivacy()
    privacy.remember_secrets({code: "[MfaPlaceholder]"})
    # caller variables are not matched over several fields
    privacy.remember({"zip": "1234"})
    description = "\n".join(f'I{i + 1}[:]<input type="text" name="d{i}"></input>' for i in range(8))
    actions: list[InteractionAction] = [FillAction(id=f"I{i + 1}", value="<sample_value>") for i in range(8)]
    states = {f"I{i + 1}": ElementState(value=digit) for i, digit in enumerate(code)}
    states["I7"] = ElementState(value="12")
    states["I8"] = ElementState(value="34")
    page = _page(states, description=description, actions=actions)
    shown = privacy.states(page.states)
    assert [shown[f"I{i + 1}"].value for i in range(6)] == ["[MfaPlaceholder]"] * 6
    space = build_act_space(page, display_text=privacy.text, shown_states=shown)
    values = [element.get("value") for element in space.elements]
    assert values == ["[MfaPlaceholder]"] * 6 + ["12", "34"]


@pytest.mark.parametrize(
    "shown",
    [
        "5555 5555 5555 4444",
        "5555-5555-5555-4444",
        "5555.5555.5555.4444",
        "5555\u00a05555\u00a05555\u00a04444",
        "5555\u200b5555\u200b5555\u200b4444",
        "５５５５５５５５５５５５４４４４",
    ],
)
def test_a_vault_secret_the_page_reformats_in_a_field_is_masked_in_every_model_input(shown: str) -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember_secrets({"5555555555554444": "{{card_number}}", "jane.roe@example.org": "{{email}}"})
    states = {
        **STATES,
        "I1": ElementState(value=shown, invalid=True, error=f"Card {shown} was declined"),
        # a message the browser cut inside the reformatted secret
        "I4": ElementState(value="JANE.ROE@EXAMPLE.ORG", error=f"Card {shown[:12]}", error_truncated=True),
    }
    page = _page(states)
    shown_states = privacy.states(page.states)
    space = build_act_space(page, display_text=privacy.text, display_cut=privacy.cut_text, shown_states=shown_states)
    elements = {e["index"]: e for e in space.elements}
    assert elements["I1"]["value"] == "{{card_number}}"
    assert elements["I1"]["error"] == "Card {{card_number}} was declined"
    assert elements["I4"]["value"] == "{{email}}" and elements["I4"]["error"] == "Card {{card_number}}"
    # the targets' questions are built from the same element
    criteria = space.targets["TYPE_TEXT"]["I1"].criteria
    assert criteria["current_value"] == "{{card_number}}" and criteria["error"] == "Card {{card_number}} was declined"
    # the errors the history keeps once an action ran
    names = accessible_names(page)
    assert field_errors(page, display_text=privacy.text, display_cut=privacy.cut_text, shown_states=shown_states) == [
        f"{names['I1']}: Card {{{{card_number}}}} was declined",
        f"{names['I4']}: Card {{{{card_number}}}}",
    ]
    # the page's own states stay as they are: a typed value is compared on them (`readback`)
    assert page.states["I1"].value == shown
    # other values, and a select's options, are left alone
    assert elements["I3"]["value"] == "United States" and shown_states["I3"] == STATES["I3"]


def test_act_privacy_states_are_masked_again_once_the_vault_typed_another_secret() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    states = {"I1": ElementState(value="5555 5555 5555 4444"), "I4": ElementState(value="jane roe 1984")}
    assert privacy.states(states) is states
    privacy.remember_secrets({"5555555555554444": "{{card_number}}"})
    first = privacy.states(states)
    assert first["I1"].value == "{{card_number}}" and first["I4"].value == "jane roe 1984"
    # the same states are masked once per set of secrets
    assert privacy.states(states) is first
    privacy.remember_secrets({"janeroe1984": "{{username}}"})
    assert privacy.states(states)["I4"].value == "{{username}}"


def test_a_caller_value_holding_a_vault_secret_stays_masked_whole_in_a_field() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember({"email": "janeprivate@example.test"})
    # the vault typed a username inside the caller's value: `states` masks it there, not only as a whole word
    privacy.remember_secrets({"jane": "{{username}}"})
    states = {
        **STATES,
        "I1": ElementState(value="janeprivate@example.test", error="janeprivate@example.test is taken"),
    }
    page = _page(states)
    space = build_act_space(page, display_text=privacy.text, shown_states=privacy.states(page.states))
    element = next(e for e in space.elements if e["index"] == "I1")
    assert element["value"] == "{{email}}" and element["error"] == "{{email}} is taken"
    # a placeholder on its own is kept whole
    assert privacy.text("{{username}} signed in") == "{{username}} signed in"


def test_a_caller_value_and_a_vault_secret_overlapping_in_a_field_both_stay_hidden() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember({"email": "roe@example.org"})
    privacy.remember_secrets({"janeroe": "cooljohnny1567"})
    # the vault's username, reformatted, runs into the caller's email
    state = ElementState(value="", invalid=True, error="Jane roe@example.org is invalid")
    shown = privacy.states({"I1": state})["I1"]
    assert shown.error == "{{email}} is invalid"


def test_a_cut_caller_value_holding_a_vault_secret_is_masked_from_its_start() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember({"email": "JANEprivate@example.test"})
    privacy.remember_secrets({"jane": "cooljohnny1567"})
    state = ElementState(value="", error="Not accepted: " + "x" * 126 + "JANEprivat", error_truncated=True)
    error = privacy.states({"I1": state})["I1"].error
    assert error is not None and error.endswith("x{{email}}") and "privat" not in error


def test_a_vault_placeholder_written_in_a_field_is_not_masked_again() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    # the card's placeholder holds the CVV the vault typed
    privacy.remember_secrets({"5555555555554444": "4242 4242 4242 4242", "424": "[CardCVVPlaceholder]"})
    states = {
        **STATES,
        "I1": ElementState(value="5555 5555 5555 4444", invalid=True, error="Card 5555-5555-5555-4444 declined"),
    }
    page = _page(states)
    space = build_act_space(
        page, display_text=privacy.text, display_cut=privacy.cut_text, shown_states=privacy.states(page.states)
    )
    element = next(e for e in space.elements if e["index"] == "I1")
    assert element["value"] == "4242 4242 4242 4242"
    assert element["error"] == "Card 4242 4242 4242 4242 declined"
    # the history and the writer mask the same text again: it stays as it is
    assert privacy.text("4242 4242 4242 4242") == "4242 4242 4242 4242"
    assert privacy.cut_text("Card 4242 4242 4242 4242") == "Card 4242 4242 4242 4242"
    # the CVV is still masked on its own
    assert privacy.text("CVV 424") == "CVV [CardCVVPlaceholder]"


def test_a_cut_text_masks_every_match_its_cut_value_overlaps() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember({"city": "New York", "street": "York Road"})
    privacy.remember_secrets({"janenew": "cooljohnny1567"})
    # the street's start at the cut overlaps the city, which overlaps the username the page reformatted
    state = ElementState(value="", error="Not accepted: " + "x" * 119 + "Jane New York Roa", error_truncated=True)
    error = privacy.states({"I1": state})["I1"].error
    assert error is not None and not any(part in error for part in ("Jane", "New", "York", "Roa")), error


def test_a_caller_value_inside_text_shaped_like_a_vault_placeholder_is_masked() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember({"first": "John", "pin": "4242"})
    privacy.remember_secrets({"Jane Roe": "John Doe", "5555555555554444": "4242 4242 4242 4242"})
    # only a vault secret inside a placeholder of digits is kept as it is: a caller value is always masked
    assert privacy.text("Signed in as John Doe") == "Signed in as {{first}} Doe"
    assert "4242" not in privacy.text("Card 4242 4242 4242 4242").replace("{{pin}}", "")
    shown = privacy.states({"I1": ElementState(value="John Doe")})["I1"]
    assert shown.value == "{{first}} Doe"


def test_a_vault_secret_inside_its_own_placeholder_keeps_the_placeholder_whole() -> None:
    from notte_core.act.privacy import ActPrivacy

    privacy = ActPrivacy()
    privacy.remember_secrets({"john": "cooljohnny1567"})
    shown = privacy.states({"I1": ElementState(value="john", error="john is taken")})["I1"]
    assert shown.value == "cooljohnny1567" and shown.error == "cooljohnny1567 is taken"
    # the later passes on the masked text keep it as it is
    assert privacy.text("cooljohnny1567 is taken") == "cooljohnny1567 is taken"
    assert privacy.shown("Signed in as cooljohnny1567") == "Signed in as cooljohnny1567"
    # the secret on its own is still masked
    assert privacy.text("Hello john") == "Hello cooljohnny1567"
