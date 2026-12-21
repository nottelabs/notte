from notte_browser.driver import Page

# Login credentials are only filled on http(s) pages: tests serve their HTML at this URL instead of `set_content`
# (which leaves the page on about:blank).
WEB_PAGE_URL = "https://vault-test.example/"


async def serve_page(page: Page, html: str, url: str = WEB_PAGE_URL) -> None:
    """Navigate `page` to `url`, served with `html` by a route: no network involved."""
    await page.route(url, lambda route: route.fulfill(body=html, content_type="text/html"))
    _ = await page.goto(url, wait_until="load")
