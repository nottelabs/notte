---
title: Selenium
description: Run Selenium WebDriver commands on a hosted Notte browser through a local ChromeDriver bridge.
type: guide
reviewed: 2026-12-08
readFirst:
  - control/cdp
related:
  - control/cdp
  - integrations/agent-browser
  - sessions/lifecycle
---

Use Selenium's standard navigation, element, wait and action APIs with a Notte browser. The Python and TypeScript examples in [`examples/selenium`](https://github.com/nottelabs/notte/tree/main/examples/selenium) connect a local ChromeDriver to the Notte session through a small loopback bridge. Chrome runs on Notte, so you need no local Chrome installation.

## Before you begin

You need:

- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).
- Python 3.12 or later, and Node.js 24 or later for the TypeScript example.
- A clone of the [Notte repository](https://github.com/nottelabs/notte). Open `examples/selenium`.

## Install a matching ChromeDriver

Create a Python virtual environment and install the requirements. Then run `install_driver.py` and set `CHROMEDRIVER_PATH` to the path it prints.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export NOTTE_API_KEY=your-notte-api-key
python install_driver.py
export CHROMEDRIVER_PATH=<path printed by install_driver.py>
```

The script starts a temporary session to read the hosted browser's version, closes it, and downloads the matching driver from [Chrome for Testing](https://googlechromelabs.github.io/chrome-for-testing/). You can also point `CHROMEDRIVER_PATH` at a matching ChromeDriver you already have.

## Run the example

With the same environment, run the Python or TypeScript example:

```bash tab=Python
python main.py
```

```bash tab=TypeScript
npm ci
npm start
```

Each example closes the driver, the bridge and the Notte session it started.

## Use your existing Selenium code

Call the example's `connect_driver` (Python) or `connectDriver` (TypeScript) with the bridge's address, then use normal WebDriver methods. Keep the bridge open only while the Notte session runs, and always quit the driver before you close the bridge.

The bridge binds only to `127.0.0.1`. ChromeDriver's [remote debugging restrictions](https://developer.chrome.com/docs/chromedriver/help/operation-not-supported-when-using-remote-debugging) apply. For example, you cannot resize the window.

## Check that it worked

Both examples print `Example Domain`. In [Sessions](https://console.notte.cc/sessions) in the Notte Console, the run shows as a closed session.

## Troubleshooting

### A WebDriver command fails with "operation not supported"

ChromeDriver is attached to a remote browser over remote debugging, which blocks some commands, such as window resizing. Remove the command, or set the viewport when you start the session. See [Configuration](/docs/sessions/configuration).
