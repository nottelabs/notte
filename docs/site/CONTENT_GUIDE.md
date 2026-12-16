# Content guide

Every docs page is one Markdown file. The Markdown is the source of truth: the site renders it, and `/docs/<path>.md` serves it (almost) as-is to agents. So no JSX, no MDX components.

## Files

- A page at path `sessions/lifecycle` lives at `content/docs/sessions/lifecycle.md`.
- The page at path `sessions` (a group overview) lives at `content/docs/sessions.md`.
- The docs home (path `""`) lives at `content/docs/index.md`.
- Every path is listed in `content/nav.json`. Write exactly those paths. Do not add pages that are not in the nav.

## Frontmatter

```yaml
---
title: Profiles
description: One sentence, imperative or descriptive, that says what the reader can do on this page. It is the sidebar/sitemap summary.
type: guide            # one of: overview | get-started | guide | concept | reference | help
reviewed: 2026-12-07
readFirst:             # 0-2 paths the reader should read before this page (shown as "Read first" in the sitemap)
  - logins/browser-state
related:               # 1-4 paths for the "Next steps" list (rendered automatically, do not also write a Next steps section)
  - logins/vaults
  - sessions/configuration
---
```

Do not repeat the title as an `# H1` in the body. The body starts with the intro paragraph.

## Page template (guides)

1. Intro paragraph (2-4 sentences): what this is, when to use it, link to the concept page that compares it with alternatives.
2. `## Before you begin`: what you need (API key in `NOTTE_API_KEY`, SDK install).
3. One `##` section per task, named as an action: "Save a profile", "Start a session from a profile". Each has a short paragraph and one complete runnable example.
4. `## Check that it worked`: how the reader confirms the result (what it prints, where to look in the Console).
5. `## Troubleshooting`: one `### \`error_code\`` or `### Symptom in plain words` per problem, each with cause and fix in 1-3 sentences.

Concept pages (`type: concept`) skip 2, 4 and 5 and use a comparison table where it helps. Reference pages are dense and scannable.

## Code tabs

Code that exists in several languages is written as **adjacent** fenced blocks, each with a `tab=` meta. The site renders them as one tabbed block, and `?lang=python` keeps only one language in the Markdown export.

````md
```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()
with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
// ...
```

```bash tab=cURL
curl -X POST https://api.notte.cc/sessions/start \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```
````

Tab names: `Python`, `TypeScript`, `cURL`. Install commands use the same tabs (`pip install notte-sdk` / `npm install notte-sdk`). Single-language blocks have no `tab=`. Optionally add `file=name.py` to the meta for a filename caption.

Examples must be real: use the actual Notte SDK/API (check the existing pages at `https://docs.notte.cc/<path>.md` and the OpenAPI at `https://api.notte.cc/openapi.json`). Never invent parameters. Prefer complete programs that run as-is for the first example on a page.

## Callouts

GitHub alert syntax only: `> [!NOTE]`, `> [!TIP]`, `> [!WARNING]`. Use sparingly, at most two per page.

## Links

Internal links are absolute site paths without `.md`: `[Profiles](/docs/logins/profiles)`, with anchors allowed `(/docs/logins/profiles#save-a-profile)`. External links are full URLs.

## Voice

Plain, direct, second person, present tense. Short sentences. One idea per paragraph. No marketing words ("seamless", "powerful", "robust", "effortlessly"), no "In this guide we will". Say what happens and what the reader gets. Use `code` for every parameter, field, status, env var and error code.
