"""What observe returns, records and screenshots never holds a value the session's vault typed.

A page can copy what was typed into its title, its URL or another tab, and keeps showing it after the vault is
detached or replaced: the observation (metadata and tabs included), the trajectory and the screenshot mask cover every
secret the session typed or holds, as a scrape does.
"""

from urllib.parse import quote

import pytest
from notte_browser.session import LocalActDriver, NotteSession
from notte_browser.vault import VaultSecretsScreenshotMask
from notte_core.actions import FillAction
from notte_core.credentials import CARD_NUMBER, EMAIL
from notte_core.observation import Observation

from tests.mock.mock_vault import MockVault
from tests.mock.web_page import WEB_PAGE_URL, serve_page

SECRET_EMAIL = "real_user@example.com"  # pragma: allowlist secret
SECRET_CARD = "4111111111111111"  # pragma: allowlist secret

# A review screen that copies what was typed into its title and its own URL, as the page formats it.
PAGE = """<html><head><title>Review</title></head><body>
<input id="email" type="email"><input id="card" type="text" autocomplete="cc-number">
<div id="host"></div>
<script>
document.getElementById("host").attachShadow({mode: "open"}).innerHTML = "<button>Continue</button>";
const update = () => {
  const email = document.getElementById("email").value;
  const card = document.getElementById("card").value.replace(/(\\d{4})(?=\\d)/g, "$1 ");
  document.title = "Review " + email + " " + card;
  history.replaceState(null, "", "/review?email=" + encodeURIComponent(email) + "#" + email);
};
document.getElementById("email").addEventListener("input", update);
document.getElementById("card").addEventListener("input", update);
</script></body></html>"""

SPELLINGS = (
    SECRET_EMAIL,
    "real_user%40example.com",
    SECRET_CARD,
    "4111 1111 1111 1111",
)


def _vault() -> MockVault:
    vault = MockVault({WEB_PAGE_URL: {"email": SECRET_EMAIL}})
    vault.set_credit_card(
        card_holder_name="Jane Roe", card_number=SECRET_CARD, card_cvv="737", card_full_expiration="03/31"
    )
    return vault


async def _fill(session: NotteSession) -> None:
    await serve_page(session.window.page, PAGE)
    for selector, value in (("#email", EMAIL), ("#card", CARD_NUMBER)):
        result = await session.aexecute(FillAction(selector=selector, value=value), raise_on_failure=True)
        assert result.success
    # the page shows the secrets back in its title and URL
    assert SECRET_EMAIL in await session.window.page.title()
    assert "real_user%40example.com" in session.window.page.url


def _assert_masked(observation: Observation) -> None:
    serialized = observation.model_dump_json()
    for secret in SPELLINGS:
        assert secret not in serialized
        assert secret not in observation.metadata.title and secret not in observation.metadata.url
        for tab in observation.metadata.tabs:
            assert secret not in tab.title and secret not in tab.url


@pytest.mark.asyncio
async def test_secret_the_page_copies_into_its_title_url_and_tabs_is_masked_in_the_observation() -> None:
    async with NotteSession(headless=True, vault=_vault()) as session:
        await _fill(session)
        # another tab shows the email in its title and URL too
        other = await session.window.page.context.new_page()
        await serve_page(
            other,
            f"<html><head><title>Signed in as {SECRET_EMAIL}</title></head><body>hi</body></html>",
            url=f"{WEB_PAGE_URL}account?user={quote(SECRET_EMAIL)}",
        )

        observation = await session.aobserve()

        _assert_masked(observation)
        assert len(observation.metadata.tabs) == 2
        # the placeholders are what the observation shows instead
        assert EMAIL in observation.model_dump_json()
        recorded = session.trajectory.last_observation
        assert recorded is not None
        _assert_masked(recorded)


@pytest.mark.asyncio
@pytest.mark.parametrize("replace", [False, True], ids=["detached", "replaced"])
async def test_secret_typed_before_the_vault_is_detached_or_replaced_stays_masked(replace: bool) -> None:
    async with NotteSession(headless=True, vault=_vault()) as session:
        await _fill(session)

        session.vault = MockVault({"https://other.example/": {"email": "someone@other.example"}}) if replace else None
        observation = await session.aobserve()

        _assert_masked(observation)
        assert observation.element_states is not None
        for state in observation.element_states.values():
            assert state.value is None or all(secret not in state.value for secret in SPELLINGS)
        assert all(secret not in observation.space.description for secret in SPELLINGS)
        # the window's log lines show the page URL masked
        assert all(secret not in session.window.log_url(session.window.page.url) for secret in SPELLINGS)
        # the screenshot still hides the field holding the value
        mask = session.window.screenshot_mask
        assert isinstance(mask, VaultSecretsScreenshotMask)
        assert len(await mask.mask(session.window.page)) >= 2


@pytest.mark.asyncio
async def test_observe_without_vault_is_unchanged() -> None:
    async with NotteSession(headless=True) as session:
        await serve_page(session.window.page, PAGE)
        _ = await session.window.page.fill("#email", SECRET_EMAIL)
        _ = await session.window.page.dispatch_event("#email", "input")

        observation = await session.aobserve()

        assert SECRET_EMAIL in observation.metadata.title
        assert session.window.screenshot_mask is None


@pytest.mark.asyncio
async def test_act_reads_the_page_its_masked_observation_was_built_from() -> None:
    async with NotteSession(headless=True, vault=_vault()) as session:
        await _fill(session)
        driver = LocalActDriver(session)

        page = await driver.observe(None)
        last = session.trajectory.last_observation
        assert last is not None and SECRET_EMAIL not in last.metadata.url

        # the observation was built from the session's snapshot: act keeps its live state, and compares the page
        # as it is with the live one (the decision request masks it, `ActPrivacy.page`)
        assert driver._snapshot is session._snapshot  # pyright: ignore[reportPrivateUsage]
        assert page.url == session.window.page.url
        assert await driver.is_fresh(page, None)
        # a target in a shadow root is checked against a new snapshot, selectors included
        shadow = [a for a in page.actions if a.selector is not None and a.selector.in_shadow_root]
        assert len(shadow) == 1
        assert await driver.is_fresh(page, shadow[0].id)
        # what the observation serializes keeps the page URL in the selectors masked
        observed = [a for a in last.space.interaction_actions if a.id == shadow[0].id]
        assert observed[0].selector is not None and observed[0].selector.notte_selector is not None
        assert "real_user%40example.com" not in observed[0].selector.notte_selector
