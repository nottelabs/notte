"""A page that echoes what the vault typed into its markup (an element's id, class, type, tabindex, tag name, a
`<select>`'s options, an iframe's title) gets none of it back from observe, and the actions observe returns are
still executed on the elements they were observed on."""

from urllib.parse import quote

import pytest
from notte_browser.session import LocalActDriver, NotteSession
from notte_core.actions import FillAction, InteractionAction, SelectDropdownOptionAction
from notte_core.credentials import EMAIL, PASSWORD
from notte_core.credentials.base import CredentialsDict
from notte_core.observation import Observation

from tests.mock.mock_vault import MockVault

URL = "https://private.test/"
SECRET_PASSWORD = "canary7pass91"  # pragma: allowlist secret
SECRET_EMAIL = "real.user@example.com"  # pragma: allowlist secret
LEAKS = (SECRET_PASSWORD, SECRET_PASSWORD.upper(), SECRET_EMAIL, quote(SECRET_EMAIL), "canary7")

PAGE = """
<input id="email" type="email" name="email">
<input id="pw" type="password" name="password">
<button id="pay" onclick="this.dataset.clicked = 1">Pay</button>
<button id="menu">Menu</button>
<select id="ship"><option value="std">Standard</option><option value="exp">Express</option></select>
<iframe id="frame" name="checkout" srcdoc="<button onclick='this.dataset.clicked = 1'>Frame pay</button>"></iframe>
"""

# what the page's own script does with the values once typed (run here from the test)
ECHO = """([pw, email]) => {
  const pay = document.getElementById("pay");
  pay.id = pw;
  pay.className = "btn " + pw.toUpperCase();
  pay.title = email;
  pay.setAttribute("placeholder", encodeURIComponent(email));
  const menu = document.getElementById("menu");
  menu.setAttribute("aria-expanded", pw);
  menu.setAttribute("tabindex", pw);
  const field = document.createElement("input");
  field.setAttribute("type", pw);
  field.setAttribute("name", "note");
  document.body.append(field);
  const custom = document.createElement("x-" + pw);
  custom.setAttribute("role", "button");
  custom.textContent = "Custom";
  custom.onclick = () => { custom.dataset.clicked = 1; };
  document.body.append(custom);
  document.getElementById("ship").append(new Option("Send to " + email, email));
  document.getElementById("frame").title = email;
}"""


def _action(obs: Observation, label: str) -> InteractionAction:
    return next(action for action in obs.space.interaction_actions if action.text_label == label)


@pytest.mark.asyncio
async def test_a_secret_the_page_echoes_in_its_markup_never_leaves_observe() -> None:
    credentials: CredentialsDict = {"email": SECRET_EMAIL, "password": SECRET_PASSWORD}
    async with NotteSession(headless=True) as session:
        page = session.window.page
        _ = await page.route(URL, lambda route: route.fulfill(body=PAGE, content_type="text/html"))
        _ = await page.goto(URL)
        session.vault = MockVault({URL: credentials})
        _ = await session.aobserve()
        for selector, placeholder in (("#email", EMAIL), ("#pw", PASSWORD)):
            result = await session.aexecute(FillAction(selector=selector, value=placeholder), raise_on_failure=True)
            assert result.success
        _ = await page.evaluate(ECHO, [SECRET_PASSWORD, SECRET_EMAIL])
        await page.wait_for_function("document.getElementById('frame').contentDocument?.querySelector('button')")

        obs = await session.aobserve()
        returned = obs.model_dump_json()
        for leak in LEAKS:
            assert leak not in returned, leak
        assert EMAIL in obs.space.description and "Custom" in obs.space.description

        # act() decides on the selectors observed, so its freshness check against a new snapshot still matches
        observed = await LocalActDriver(session, capture_signatures=False).observe(obs)
        nodes = session.snapshot.dom_node.interaction_nodes_by_id
        for action in observed.actions:
            assert action.selector == nodes[action.id].computed_attributes.selectors, action.id

        # the actions observe returned act on the elements they were observed on
        frame = page.frame_locator("#frame")
        for label, clicked in (
            ("Pay", page.locator("button.btn")),
            ("Custom", page.locator(f"x-{SECRET_PASSWORD}")),
            ("Frame pay", frame.locator("button")),
        ):
            result = await session.aexecute(_action(obs, label), raise_on_failure=True)
            assert result.success, label
            assert await clicked.get_attribute("data-clicked") == "1", label
        select = next(
            action for action in obs.space.interaction_actions if (action.description or "").startswith("<select")
        )
        chosen = SelectDropdownOptionAction(id=select.id, value="exp", selector=select.selector)
        assert (await session.aexecute(chosen, raise_on_failure=True)).success
        assert await page.input_value("#ship") == "exp"
