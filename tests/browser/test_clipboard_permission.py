import pytest
from notte_browser.session import NotteSession
from playwright.async_api import Route

# localhost is a secure context, so navigator.clipboard exists there.
PAGE_URL = "http://localhost/clipboard"

READ_CLIPBOARD = """async () => {
    const permission = await navigator.permissions.query({ name: "clipboard-read" });
    try {
        await navigator.clipboard.readText();
        return { permission: permission.state, read: "allowed" };
    } catch (error) {
        return { permission: permission.state, read: error.name };
    }
}"""


@pytest.mark.asyncio
async def test_default_context_does_not_grant_clipboard_read() -> None:
    async with NotteSession(headless=True) as session:
        page = session.window.page

        async def fulfill(route: Route) -> None:
            await route.fulfill(content_type="text/html", body="<p>page</p>")

        await page.route(PAGE_URL, fulfill)
        _ = await page.goto(PAGE_URL)
        result = await page.evaluate(READ_CLIPBOARD)

    assert result["permission"] != "granted"
    assert result["read"] == "NotAllowedError"
