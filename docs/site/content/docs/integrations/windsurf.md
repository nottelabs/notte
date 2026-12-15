---
title: Windsurf
description: Use the Notte CLI from Cascade in Windsurf to open, inspect and close a cloud browser.
type: guide
reviewed: 2026-12-12
related:
  - cli
  - cli/skill
  - cli/page
  - get-started/agent-setup
---

Cascade can drive Notte from the Windsurf terminal. Use this setup when you want to review the commands your assistant runs.

## Set up the terminal

Open the integrated terminal in your project. On macOS or Linux, install the [Notte CLI](/docs/cli) and sign in.

```bash
curl -fsSL https://notte.cc/install-cli.sh | sh
notte auth login
notte auth status
```

Complete sign-in in your browser. Once the terminal reports that you're authenticated, run `notte skill add` and select Windsurf if offered. You can also give Cascade the [browser workflow](/docs/get-started/agent-setup#add-instructions-to-your-project) directly.

## Check that it worked

In Cascade, ask for a terminal run and review each command before approving it.

```text
Use the notte CLI to start a session and share its viewer URL.
Open https://example.com, observe the page and report the heading.
Stop the session even if a step fails.
```

Open the viewer URL during the run, or check the [recording](/docs/observability/recordings) afterwards. The heading should read “Example Domain”.

## Troubleshooting

If Cascade cannot find `notte`, open a new terminal and run `notte --help`. If authentication fails, run `notte auth status` in the same terminal Cascade uses and [sign in again](/docs/cli/auth).
