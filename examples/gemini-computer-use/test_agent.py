import asyncio
import base64
import json
import os
import secrets
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import agent
import httpx
from notte_sdk import NotteClient
from playwright.async_api import BrowserType, async_playwright


async def closed(client, session_id):
    for _ in range(30):
        if (await asyncio.to_thread(client.sessions.status, session_id)).status == "closed":
            return
        await asyncio.sleep(0.5)
    raise AssertionError("The browser session did not close")


class ComputerUseTests(unittest.IsolatedAsyncioTestCase):
    async def test_safety_decisions_prevent_browser_access(self):
        for decision in ["require_confirmation", "blocked", "unknown", False]:
            with self.subTest(decision=decision), self.assertRaises(PermissionError):
                await agent.execute(None, "click", {"safety_decision": {"decision": decision}})

    async def test_tab_without_playwright_viewport_uses_computer_viewport(self):
        clicks = []

        async def click(x, y, **_):
            clicks.append((x, y))

        page = SimpleNamespace(viewport_size=None, mouse=SimpleNamespace(click=click))
        await agent.execute(page, "click", {"x": 500, "y": 250})
        self.assertEqual(clicks, [(720, 225)])

    @unittest.skipUnless(os.getenv("NOTTE_GEMINI_LIVE") == "1", "Opt-in cloud browser test")
    async def test_form_actions_and_confirmation(self):
        self.assertTrue(os.getenv("NOTTE_API_URL"), "Choose the browser API explicitly")
        client = NotteClient()
        with client.Session(max_duration_minutes=3) as session:
            async with async_playwright() as driver:
                browser = await driver.chromium.connect_over_cdp(session.cdp_url())
                try:
                    page = await browser.contexts[0].new_page()
                    await page.set_viewport_size({"width": 1440, "height": 900})
                    # A browser with a native persona fits the window to the persona's screen, so a
                    # small screen grants less. Screenshots and coordinates keep 1440x900.
                    granted, fitted = await page.evaluate(
                        "[[innerWidth, innerHeight], [Math.min(1440, screen.availWidth - (outerWidth - innerWidth)),"
                        " Math.min(900, screen.availHeight - (outerHeight - innerHeight))]]"
                    )
                    self.assertIn(granted, ([1440, 900], fitted))
                    await page.set_content(
                        "<input aria-label=\"Name\"><button onclick=\"document.title='Saved '+document.querySelector('input').value\">Save</button>"
                    )

                    async def point(selector, target=None):
                        box = await (target or page).locator(selector).bounding_box()
                        return {
                            "x": int((box["x"] + box["width"] / 2) * 1000 / 1440),
                            "y": int((box["y"] + box["height"] / 2) * 1000 / 900),
                        }

                    await agent.execute(page, "click", await point("input"))
                    await agent.execute(page, "type", {"text": "Replace me"})
                    await agent.execute(page, "hotkey", {"keys": ["CTRL", "A"]})
                    await agent.execute(page, "type", {"text": "Ada"})
                    self.assertEqual(await page.locator("input").input_value(), "Ada")
                    save = await point("button")
                    with self.assertRaises(PermissionError):
                        await agent.execute(
                            page, "click", {**save, "safety_decision": {"decision": "require_confirmation"}}
                        )
                    self.assertEqual(await page.title(), "")
                    await agent.execute(page, "click", save)
                    self.assertEqual(await page.title(), "Saved Ada")
                    with self.assertRaises(ValueError):
                        await agent.execute(page, "click", {"x": 1000, "y": 2})
                    with self.assertRaises(ValueError):
                        await agent.execute(page, "shell", {})
                    await page.set_content(
                        "<button onclick=\"window.open('about:blank','_blank').document.title='Popup'\">Open</button>"
                    )
                    destination = await agent.perform(page, "click", await point("button"))
                    self.assertIsNot(destination, page)
                    self.assertEqual(await destination.title(), "Popup")
                    self.assertEqual(await destination.evaluate("[innerWidth, innerHeight]"), granted)
                    await destination.set_content("<button onclick=\"document.title='Clicked'\">Popup</button>")
                    await agent.execute(destination, "click", await point("button", destination))
                    self.assertEqual(await destination.title(), "Clicked")
                finally:
                    await browser.close()
        await closed(client, session.session_id)

    @unittest.skipUnless(os.getenv("NOTTE_GEMINI_LIVE") == "1", "Opt-in cloud browser test")
    async def test_delayed_popup_replans_stale_action(self):
        client, ids = NotteClient(), []
        original = client.sessions.start

        def start(**kwargs):
            result = original(**kwargs)
            ids.append(result.session_id)
            return result

        class Provider:
            calls = 0
            state = None

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

            @property
            def interactions(self):
                return self

            async def create(provider, **request):
                provider.calls += 1
                number = provider.calls
                if number == 2:
                    await asyncio.sleep(3)
                if number == 3:
                    provider.state = request["input"][0]["result"]
                step = (
                    SimpleNamespace(
                        type="function_call", id=f"call-{number}", name="click", arguments={"x": 50, "y": 50}
                    )
                    if number == 1
                    else SimpleNamespace(
                        type="function_call", id=f"call-{number}", name="type", arguments={"text": "stale"}
                    )
                    if number == 2
                    else SimpleNamespace(type="model_output", content=[SimpleNamespace(type="text", text="Done")])
                )
                return SimpleNamespace(id=f"interaction-{number}", status="completed", steps=[step])

        provider = Provider()
        html = """<button style="position:absolute;left:20px;top:20px;width:100px;height:50px" onclick="setTimeout(()=>{const p=window.open('about:blank');p.document.write('<title>Popup</title><input autofocus oninput=&quot;document.title=String.fromCharCode(83,116,97,108,101)&quot;>');p.document.close()},2500)">Open</button>"""
        try:
            with (
                patch.object(client.sessions, "start", side_effect=start),
                patch.object(agent, "NotteClient", return_value=client),
                patch.object(agent.genai, "Client", return_value=SimpleNamespace(aio=provider)),
                patch.dict(
                    os.environ,
                    {"GEMINI_API_KEY": "integration-test-not-a-real-key"},  # pragma: allowlist secret
                ),  # pragma: allowlist secret
            ):
                result = await agent.run(
                    "Open the new tab", "data:text/html;base64," + base64.b64encode(html.encode()).decode()
                )
            self.assertEqual(provider.calls, 3)
            self.assertIn("not executed", provider.state[0]["text"])
            self.assertTrue(provider.state[1]["data"])
            self.assertEqual(result["title"], "Popup")
            self.assertEqual(result["actions"], 1)
            self.assertEqual(ids, [result["session_id"]])
        finally:
            for session_id in ids:
                await closed(client, session_id)

    @unittest.skipUnless(os.getenv("NOTTE_GEMINI_LIVE") == "1", "Opt-in cloud browser test")
    async def test_provider_failure_closes_browser(self):
        self.assertTrue(os.getenv("NOTTE_API_URL"))
        client, ids = NotteClient(), []
        original = client.sessions.start

        def start(**kwargs):
            result = original(**kwargs)
            ids.append(result.session_id)
            return result

        requests = []

        def respond(request):
            requests.append(json.loads(request.content))
            return httpx.Response(401, json={"error": {"code": 401, "message": "Private provider diagnostic"}})

        transport = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        original_provider = agent.genai.Client

        def provider(**kwargs):
            kwargs["http_options"]["httpx_async_client"] = transport
            return original_provider(**kwargs)

        original_connect = BrowserType.connect_over_cdp

        async def connect(browser_type, *args, **kwargs):
            browser = await original_connect(browser_type, *args, **kwargs)
            original_close = browser.close

            async def close():
                await original_close()
                raise RuntimeError("Cleanup transport error https://private.invalid/credential")

            browser.close = close
            return browser

        try:
            with (
                patch.object(client.sessions, "start", side_effect=start),
                patch.object(agent, "NotteClient", return_value=client),
                patch.object(agent.genai, "Client", side_effect=provider),
                patch.object(BrowserType, "connect_over_cdp", new=connect),
                patch.dict(
                    os.environ,
                    {"GEMINI_API_KEY": "integration-test-not-a-real-key"},  # pragma: allowlist secret
                ),  # pragma: allowlist secret
            ):
                with self.assertRaisesRegex(RuntimeError, "^Gemini API error 401$"):
                    await agent.run("Read the page title")
            self.assertEqual(len(requests), 1)
            self.assertEqual(requests[0]["tools"][0]["type"], "computer_use")
            self.assertEqual(requests[0]["tools"][0]["environment"], "browser")
            self.assertEqual(len(ids), 1)
        finally:
            await transport.aclose()
            for session_id in ids:
                await closed(client, session_id)

    @unittest.skipUnless(os.getenv("NOTTE_GEMINI_LIVE") == "1", "Opt-in cloud browser test")
    async def test_provider_cancellation_closes_browser(self):
        client, ids = NotteClient(), []
        original = client.sessions.start
        entered = asyncio.Event()

        def start(**kwargs):
            result = original(**kwargs)
            ids.append(result.session_id)
            return result

        class Provider:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

            @property
            def interactions(self):
                return self

            async def create(self, **_):
                entered.set()
                await asyncio.Future()

        task = None
        try:
            with (
                patch.object(client.sessions, "start", side_effect=start),
                patch.object(agent, "NotteClient", return_value=client),
                patch.object(agent.genai, "Client", return_value=SimpleNamespace(aio=Provider())),
                patch.dict(
                    os.environ,
                    {"GEMINI_API_KEY": "integration-test-not-a-real-key"},  # pragma: allowlist secret
                ),  # pragma: allowlist secret
            ):
                task = asyncio.create_task(agent.run("Read the page title"))
                await asyncio.wait_for(entered.wait(), timeout=45)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            self.assertEqual(len(ids), 1)
        finally:
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            for session_id in ids:
                await closed(client, session_id)

    @unittest.skipUnless(os.getenv("NOTTE_GEMINI_MODEL_LIVE") == "1", "Opt-in actual Gemini model test")
    async def test_model_drives_browser(self):
        self.assertTrue(os.getenv("GEMINI_API_KEY"))
        self.assertTrue(os.getenv("NOTTE_API_URL"))
        client, ids = NotteClient(), []
        original = client.sessions.start

        def start(**kwargs):
            result = original(**kwargs)
            ids.append(result.session_id)
            return result

        try:
            with (
                patch.object(client.sessions, "start", side_effect=start),
                patch.object(agent, "NotteClient", return_value=client),
            ):
                nonce = secrets.token_hex(4).upper()
                html = f"""<title>Visual check</title><h1>Code: {nonce}</h1><label>Code<input></label><button onclick="document.title='Saved '+document.querySelector('input').value">Save</button>"""
                result = await agent.run(
                    "Read the code shown on the page. Enter it in the Code field, then click Save.",
                    "data:text/html;base64," + base64.b64encode(html.encode()).decode(),
                )
            self.assertEqual(result["title"], f"Saved {nonce}")
            self.assertGreater(result["actions"], 0)
            self.assertEqual(ids, [result["session_id"]])
        finally:
            for session_id in ids:
                await closed(client, session_id)
                print(f"Verified closed model session {session_id}")


if __name__ == "__main__":
    unittest.main()
