"""Report the Notte blog posts that are new since the last run.

This file runs inside the Agent37 sandbox. The browser runs at Notte.
"""

import json
from pathlib import Path

from notte_sdk import NotteClient

STATE = Path(__file__).with_name("state.json")

state = json.loads(STATE.read_text()) if STATE.exists() else {"runs": 0, "seen": []}

with NotteClient().Session() as session:
    # session.page is a Playwright page connected to the Notte browser over CDP.
    page = session.page
    page.goto("https://www.notte.cc/blog")
    titles = page.locator("a[href^='/blog/'] h3").all_inner_texts()
if not titles:
    raise SystemExit("The browser found no posts")

new = [title for title in titles if title not in state["seen"]]
state = {"runs": state["runs"] + 1, "seen": state["seen"] + new}
STATE.write_text(json.dumps(state))
print(json.dumps({"run": state["runs"], "new": new}))
