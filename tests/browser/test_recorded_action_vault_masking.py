"""A vault secret the page copies into an element (its text, id, class, an attribute, its tag name, its frame, the page
URL) never leaves the session in the action a result records.

The action an execution resolves is built from the element: its label, its accessible name and its selectors. It is
returned in `ExecutionResult.action` and `ActResult.action`, recorded in the trajectory and passed to its callbacks,
and must show the vault placeholders there, while the element is still acted on with the selectors it really has.
"""

from collections.abc import AsyncIterator
from urllib.parse import quote

import pytest
import pytest_asyncio
from notte_browser.driver import ElementHandle
from notte_browser.resolution import set_selector_generator
from notte_browser.session import NotteSession
from notte_core.actions import ClickAction, FillAction, InteractionAction
from notte_core.credentials import EMAIL, PASSWORD
from notte_core.dom_tree import NodeSelectors
from notte_core.observation import ExecutionResult, Observation

from tests.act.fakes import FakeDecider
from tests.mock.mock_vault import MockVault
from tests.mock.web_page import WEB_PAGE_URL, serve_page

SECRET_PASSWORD = "Sup3rS3cretPass"  # pragma: allowlist secret
SECRET_EMAIL = "real.user@example.com"  # pragma: allowlist secret
# every spelling of the secrets the page below writes, as a selector or a label can show it
LEAKS = (
    SECRET_PASSWORD,
    SECRET_PASSWORD.upper(),
    SECRET_PASSWORD.lower(),
    "S3cretPass",
    SECRET_EMAIL,
    SECRET_EMAIL.upper(),
    quote(SECRET_EMAIL),
    quote(SECRET_EMAIL.upper()),
    "real.user",
)

PAGE = """<html><head><title>Sign in</title></head><body>
<input id="email" type="email" name="email">
<input id="pw" type="password" name="password">
<button id="go" onclick="this.dataset.clicked = 1">Go</button>
<button id="upper" onclick="this.dataset.clicked = 1">Upper</button>
<button id="split" onclick="this.dataset.clicked = 1">Split</button>
<a id="link" href="#" onclick="this.dataset.clicked = 1; return false">Profile</a>
<button id="plain" onclick="this.dataset.clicked = 1">Plain</button>
<iframe id="frame" srcdoc="<button onclick='this.dataset.clicked = 1'>Frame go</button>"></iframe>
</body></html>"""

# what the page's own script does with the values once typed (run here from the test, as a page's `input` handler
# would): the clicked elements show them back in their text, id, class, attributes, tag name and frame, and the URL
ECHO = """([pw, email]) => {
  const go = document.getElementById("go");
  go.textContent = pw;
  go.id = pw;
  go.className = "btn " + pw;
  const upper = document.getElementById("upper");
  upper.className = "btn " + pw.toUpperCase();
  upper.title = email.toUpperCase();
  const split = document.getElementById("split");
  split.className = "btn " + pw.slice(0, 5) + " " + pw.slice(5);
  split.setAttribute("aria-label", "Sign in as " + email);
  const link = document.getElementById("link");
  link.href = "/u?e=" + encodeURIComponent(email.toUpperCase()) + "&p=" + encodeURIComponent(pw);
  const custom = document.createElement("x-" + pw.toLowerCase());
  custom.setAttribute("role", "button");
  custom.textContent = "Custom";
  custom.onclick = () => { custom.dataset.clicked = 1; };
  document.body.append(custom);
  document.getElementById("frame").id = pw;
  history.replaceState(null, "", "/?account=" + encodeURIComponent(email));
}"""


# what an act result says of its action (the execution's message, which `ActResult.message` repeats, is masked with the
# errors an action raises, not with the action)
ACT_FIELDS = {"message": True, "execution": {"message": True}}


# the button that shows the password as its text, observed as the placeholder
GO = PASSWORD


def _assert_masked(text: str, where: str) -> None:
    for leak in LEAKS:
        assert leak not in text, f"{leak!r} in {where}: {text}"


def _action(obs: Observation, label: str) -> InteractionAction:
    return next(action for action in obs.space.interaction_actions if action.text_label == label)


@pytest_asyncio.fixture(loop_scope="function")
async def session() -> AsyncIterator[NotteSession]:
    async with NotteSession(headless=True) as session:
        await serve_page(session.window.page, PAGE)
        session.vault = MockVault({WEB_PAGE_URL: {"email": SECRET_EMAIL, "password": SECRET_PASSWORD}})
        _ = await session.aobserve()
        for selector, placeholder in (("#email", EMAIL), ("#pw", PASSWORD)):
            filled = await session.aexecute(FillAction(selector=selector, value=placeholder), raise_on_failure=True)
            assert filled.success
            _assert_masked(filled.model_dump_json(), "a fill's result")
        _ = await session.window.page.evaluate(ECHO, [SECRET_PASSWORD, SECRET_EMAIL])
        await session.window.page.wait_for_function(
            "document.querySelector('iframe').contentDocument?.querySelector('button')"
        )
        yield session


def _callbacks(session: NotteSession) -> list[ExecutionResult]:
    received: list[ExecutionResult] = []

    async def on_result(result: ExecutionResult) -> None:
        received.append(result)

    session.trajectory.set_callback("execution_result", on_result)
    return received


def _results(session: NotteSession) -> list[ExecutionResult]:
    return [element for element in session.trajectory.elements if isinstance(element, ExecutionResult)]


def _recorded(session: NotteSession) -> str:
    return " ".join(result.action.model_dump_json() for result in _results(session))


async def _clicked(session: NotteSession) -> dict[str, bool]:
    page = session.window.page
    frame = page.frame_locator("iframe")
    locators = {
        GO: page.locator("button.btn").first,
        "Upper": page.locator("#upper"),
        "Split": page.locator("#split"),
        "Profile": page.locator("#link"),
        "Custom": page.locator(f"x-{SECRET_PASSWORD.lower()}"),
        "Frame go": frame.locator("button"),
        "Plain": page.locator("#plain"),
    }
    return {label: await locator.get_attribute("data-clicked") == "1" for label, locator in locators.items()}


LABELS = (GO, "Upper", "Split", "Profile", "Custom", "Frame go")


@pytest.mark.asyncio
async def test_a_click_by_id_records_the_action_with_the_secret_masked(session: NotteSession) -> None:
    received = _callbacks(session)
    obs = await session.aobserve()
    for label in LABELS:
        # by id, as a caller (or an agent) names the element: resolved from the snapshot, with the element's own text
        result = await session.aexecute(type="click", id=_action(obs, label).id, raise_on_failure=True)
        assert result.success, label
        assert isinstance(result.action, InteractionAction) and result.action.selector is not None
        _assert_masked(result.action.model_dump_json(), f"the action of {label}")
    clicked = await _clicked(session)
    assert all(clicked[label] for label in LABELS), clicked
    # the placeholders stand where the secrets were
    go = next(r.action for r in _results(session) if r.action.id == _action(obs, GO).id)
    assert isinstance(go, InteractionAction) and go.selector is not None
    assert go.text_label == PASSWORD and PASSWORD in go.selector.css_selector
    _assert_masked(_recorded(session), "the trajectory")
    assert len(received) == len(LABELS)
    _assert_masked(" ".join(result.action.model_dump_json() for result in received), "a trajectory callback")


@pytest.mark.asyncio
async def test_an_observed_action_is_executed_on_its_element_and_recorded_masked(session: NotteSession) -> None:
    obs = await session.aobserve()
    for label in LABELS:
        # the action observe returned, with the selectors it was observed with
        result = await session.aexecute(_action(obs, label), raise_on_failure=True)
        assert result.success, label
        _assert_masked(result.action.model_dump_json(), f"the action of {label}")
    clicked = await _clicked(session)
    assert all(clicked[label] for label in LABELS), clicked
    _assert_masked(_recorded(session), "the trajectory")
    # the snapshot keeps the selectors the elements really have: the next action still finds them
    node = session.snapshot.dom_node.interaction_nodes_by_id[_action(obs, GO).id]
    assert node.computed_attributes.selectors is not None
    assert SECRET_PASSWORD in node.computed_attributes.selectors.css_selector


@pytest.mark.asyncio
async def test_act_returns_and_records_the_action_with_the_secret_masked(session: NotteSession) -> None:
    received = _callbacks(session)
    obs = await session.aobserve()
    for label in (GO, "Frame go", "Custom"):
        decider = FakeDecider(choices=[{"operation": "CLICK", "click_target": _action(obs, label).id}])
        act = await session.aact(f"click {label}", decider=decider)
        assert act.status == "executed" and act.execution is not None and act.execution.success, label
        _assert_masked(act.model_dump_json(exclude=ACT_FIELDS), f"the act result of {label}")
        # what the decider read was masked already
        _assert_masked(" ".join(state.model_dump_json() for state in decider.states), "the decider's state")
    clicked = await _clicked(session)
    assert clicked[GO] and clicked["Frame go"] and clicked["Custom"]
    _assert_masked(_recorded(session), "the trajectory")
    assert len(received) == 3
    _assert_masked(" ".join(result.action.model_dump_json() for result in received), "a trajectory callback")


@pytest.mark.asyncio
async def test_a_proposed_act_action_is_masked_and_still_runs_on_its_element(session: NotteSession) -> None:
    obs = await session.aobserve()
    decider = FakeDecider(choices=[{"operation": "CLICK", "click_target": _action(obs, GO).id}])
    proposed = await session.aact("click go", decider=decider, dry_run=True)
    assert proposed.status == "proposed" and proposed.action is not None
    _assert_masked(proposed.model_dump_json(exclude=ACT_FIELDS), "a proposed act result")
    # `session.execute(result.action)` runs it, as `ActResult` says
    result = await session.aexecute(proposed.action, raise_on_failure=True)
    assert result.success
    assert (await _clicked(session))[GO]
    _assert_masked(result.action.model_dump_json(), "its execution")


@pytest.mark.asyncio
async def test_a_generated_playwright_selector_is_recorded_masked(session: NotteSession) -> None:
    async def by_text(handle: ElementHandle, _selectors: NodeSelectors) -> str | None:
        text = await handle.inner_text()
        return f'internal:role=button[name="{text}"i]'

    set_selector_generator(by_text)
    try:
        obs = await session.aobserve()
        result = await session.aexecute(type="click", id=_action(obs, GO).id, raise_on_failure=True)
    finally:
        set_selector_generator(None)
    assert result.success and (await _clicked(session))[GO]
    assert isinstance(result.action, InteractionAction) and result.action.selector is not None
    assert result.action.selector.playwright_selector is not None
    _assert_masked(result.action.model_dump_json(), "the action")


@pytest.mark.asyncio
async def test_an_element_without_a_secret_is_recorded_as_resolved(session: NotteSession) -> None:
    obs = await session.aobserve()
    plain = _action(obs, "Plain")
    result = await session.aexecute(type="click", id=plain.id, raise_on_failure=True)
    assert result.success and (await _clicked(session))["Plain"]
    node = session.snapshot.dom_node.interaction_nodes_by_id[plain.id]
    selectors = node.computed_attributes.selectors
    assert isinstance(result.action, ClickAction) and selectors is not None
    # nothing to mask: the selectors are the element's (the page URL in `notte_selector` aside)
    assert result.action.selector is not None
    assert result.action.selector.css_selector == selectors.css_selector
    assert result.action.selector.xpath_selector == selectors.xpath_selector
    assert result.action.text_label == "Plain"
