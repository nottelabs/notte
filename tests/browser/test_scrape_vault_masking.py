"""A vault secret the page shows back (a review screen echoing what was typed) never leaves a scrape.

Observe masks it in the page description; a scrape reads the same page as markdown and must mask it too: in the
markdown it returns, the document the structured extractor reads and the scrape recorded in the trajectory.
"""

import re

import pytest
from notte_browser.session import NotteSession
from notte_core.actions import FillAction
from notte_core.credentials import CARD_NUMBER, EMAIL, PASSWORD, USERNAME
from notte_core.data import DataSpace, StructuredData
from notte_core.trajectory import ExecutionResult
from pydantic import BaseModel
from typing_extensions import override

from tests.mock.mock_vault import MockVault
from tests.mock.web_page import WEB_PAGE_URL, serve_page

SECRET_EMAIL = "real_user@example.com"  # pragma: allowlist secret
SECRET_USERNAME = "jo_hn*doe"  # pragma: allowlist secret
SECRET_PASSWORD = "Tr0ub4dor&3"  # pragma: allowlist secret
SECRET_CARD = "4111111111111111"  # pragma: allowlist secret

# A review screen: what each field holds is copied into the page's text, a link and a title, as the page formats it.
PAGE = """<html><head><title>Review</title></head><body><main>
<input id="email" type="email"><input id="username" type="text"><input id="password" type="password">
<input id="card" type="text" autocomplete="cc-number">
<article><h1>Review your details</h1>
<p>Email: <span id="email-echo"></span></p>
<p>User: <span id="username-echo"></span></p>
<p>Password: <span id="password-echo"></span></p>
<p>Card: <span id="card-echo"></span></p>
<p><a id="link" href="#">profile</a></p>
<p>Encoded: <span id="encoded-echo"></span></p>
</article></main>
<script>
const echo = (id, format = v => v) => document.getElementById(id).addEventListener("input", e => {
  document.getElementById(id + "-echo").textContent = format(e.target.value);
  if (id === "email") {
    document.getElementById("link").href = "/u?e=" + encodeURIComponent(e.target.value);
    document.getElementById("encoded-echo").textContent = encodeURIComponent(e.target.value);
  }
});
echo("email"); echo("username"); echo("password"); echo("card", v => v.replace(/(\\d{4})(?=\\d)/g, "$1 "));
</script></body></html>"""

SECRETS = (
    SECRET_EMAIL,
    SECRET_USERNAME,
    SECRET_PASSWORD,
    SECRET_CARD,
    "4111 1111 1111 1111",
    "real_user%40example.com",
)


def _vault() -> MockVault:
    vault = MockVault({WEB_PAGE_URL: {"email": SECRET_EMAIL, "username": SECRET_USERNAME, "password": SECRET_PASSWORD}})
    vault.set_credit_card(
        card_holder_name="Jane Roe", card_number=SECRET_CARD, card_cvv="737", card_full_expiration="03/31"
    )
    return vault


async def _fill(session: NotteSession) -> None:
    await serve_page(session.window.page, PAGE)
    for selector, value in (
        ("#email", EMAIL),
        ("#username", USERNAME),
        ("#password", PASSWORD),
        ("#card", CARD_NUMBER),
    ):
        result = await session.aexecute(FillAction(selector=selector, value=value), raise_on_failure=True)
        assert result.success
    # the page shows each secret back
    assert SECRET_PASSWORD in await session.window.page.inner_text("#password-echo")
    assert "4111 1111 1111 1111" in await session.window.page.inner_text("#card-echo")


def _assert_masked(text: str) -> None:
    for secret in SECRETS:
        assert secret not in text
    # markdown escapes `_` and `*`: the escaped spellings are the secret too
    assert "real\\_user" not in text and "jo\\_hn" not in text


class _RecordingExtractor:
    def __init__(self) -> None:
        self.documents: list[str] = []
        self.urls: list[str] = []

    async def extract(
        self,
        *,
        url: str,
        document: str,
        response_format: type[BaseModel] | None,
        instructions: str | None,
        model: str | None = None,
        use_link_placeholders: bool = True,
    ) -> StructuredData[BaseModel]:
        self.documents.append(document)
        self.urls.append(url)
        return StructuredData(success=True, data=_Details(card="none"), error=None)


class _Details(BaseModel):
    card: str


class _Session(NotteSession):
    """A session whose structured scrapes go to a recording extractor instead of an LLM."""

    recorder: _RecordingExtractor = _RecordingExtractor()

    @override
    def _get_extractor(self) -> _RecordingExtractor:  # pyright: ignore[reportIncompatibleMethodOverride]
        return self.recorder


@pytest.mark.asyncio
@pytest.mark.parametrize("only_main_content", [False, True])
async def test_vault_secret_shown_by_the_page_is_masked_in_scraped_markdown(only_main_content: bool) -> None:
    async with NotteSession(headless=True, vault=_vault()) as session:
        await _fill(session)

        markdown = await session.ascrape(only_main_content=only_main_content)

        _assert_masked(markdown)
        # the placeholders are what the page shows instead
        assert EMAIL in markdown and PASSWORD in markdown
        recorded = session.trajectory.last_result
        assert isinstance(recorded, ExecutionResult) and isinstance(recorded.data, DataSpace)
        _assert_masked(recorded.data.markdown)

        # observe masks the same page
        observation = await session.aobserve()
        _assert_masked(observation.space.description)


@pytest.mark.asyncio
async def test_structured_scrape_sends_the_extractor_a_masked_document() -> None:
    async with _Session(headless=True, vault=_vault()) as session:
        session.recorder = _RecordingExtractor()
        await _fill(session)
        # the review page puts the email in its own URL too
        await session.window.page.evaluate(
            "history.replaceState(null, '', '/review?email=' + encodeURIComponent(document.getElementById('email').value))"
        )

        data = await session.ascrape(response_format=_Details, raise_on_failure=False)

        assert data.success
        assert len(session.recorder.documents) == 1
        _assert_masked(session.recorder.documents[0])
        assert session.recorder.urls == [f"{WEB_PAGE_URL}review?email=user@example.org"]
        recorded = session.trajectory.last_result
        assert isinstance(recorded, ExecutionResult) and isinstance(recorded.data, DataSpace)
        _assert_masked(recorded.data.markdown)


@pytest.mark.asyncio
async def test_secret_typed_before_the_vault_is_detached_stays_masked() -> None:
    async with NotteSession(headless=True, vault=_vault()) as session:
        await _fill(session)
        session.vault = None

        _assert_masked(await session.ascrape())


@pytest.mark.asyncio
async def test_scrape_without_vault_is_unchanged() -> None:
    async with NotteSession(headless=True) as session:
        await serve_page(session.window.page, PAGE)
        _ = await session.window.page.fill("#password", SECRET_PASSWORD)

        assert SECRET_PASSWORD in await session.ascrape()


# The same review screen, echoing what was typed behind layers of escapes and one inline element per digit.
ENCODED_PAGE = """<html><head><title>Review</title></head><body><main>
<input id="email" type="email"><input id="card" type="text" autocomplete="cc-number">
<article><h1>Review your details</h1>
<p><a id="link" href="#">profile</a></p>
<p>Escaped: <span id="hex"></span> and <span id="json"></span></p>
<p>Card: <span id="digits"></span></p>
</article></main>
<script>
document.getElementById("email").addEventListener("input", e => {
  const email = e.target.value;
  document.getElementById("link").href = "/u?next=" + encodeURIComponent("/review?email=" + encodeURIComponent(email));
  document.getElementById("hex").textContent = email.replace("@", "&#x40;");
  document.getElementById("json").textContent = email.replace("@", "\\\\u0040");
});
document.getElementById("card").addEventListener("input", e => {
  const digits = document.getElementById("digits");
  digits.replaceChildren(...[...e.target.value].map(d => {
    const b = document.createElement("b");
    b.textContent = d;
    return b;
  }));
});
</script></body></html>"""


@pytest.mark.asyncio
@pytest.mark.parametrize("only_main_content", [False, True])
async def test_a_secret_behind_escapes_or_split_over_inline_elements_is_masked(only_main_content: bool) -> None:
    async with NotteSession(headless=True, vault=_vault()) as session:
        await serve_page(session.window.page, ENCODED_PAGE)
        for selector, value in (("#email", EMAIL), ("#card", CARD_NUMBER)):
            result = await session.aexecute(FillAction(selector=selector, value=value), raise_on_failure=True)
            assert result.success
        # the page shows each secret back, in spellings that do not hold it as typed
        assert "real_user%2540example.com" in (await session.window.page.get_attribute("#link", "href") or "")
        assert await session.window.page.inner_text("#hex") == "real_user&#x40;example.com"
        assert await session.window.page.inner_text("#json") == "real_user\\u0040example.com"
        assert await session.window.page.locator("#digits b").count() == 16

        markdown = await session.ascrape(only_main_content=only_main_content)
        observation = await session.aobserve()

        for text in (markdown, observation.space.description):
            assert "real_user" not in text and "real\\_user" not in text, text
            assert SECRET_CARD not in re.sub(r"\D", "", text)
        assert EMAIL in markdown
