---
title: AgentMail
description: Give a Notte persona an AgentMail inbox and read sign-up and verification emails from it.
type: guide
reviewed: 2026-12-08
readFirst:
  - logins/personas
related:
  - logins/personas
  - reference/api/personas
  - reference/python/persona
---

[AgentMail](https://agentmail.to) is an email inbox API built for AI agents. A Notte [persona](/docs/logins/personas) can use an AgentMail inbox instead of the default Notte mailbox: set `email_provider` to `agentmail` when you create it, and it gets its own `@agentmail.to` address. Use that address in a sign-up form, then read the inbox for the site's verification code or link. Notte creates and manages the inbox, so you need no AgentMail account or API key.

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the SDK for your language.

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

## Create a persona with an AgentMail inbox

Pass `email_provider="agentmail"` when you create the persona. The default is `notte`.

```python tab=Python file=agentmail_persona.py
from notte_sdk import NotteClient

client = NotteClient()

# email_provider defaults to "notte"; "agentmail" gives the persona an AgentMail inbox
persona = client.Persona(email_provider="agentmail")
print(f"Persona email: {persona.info.email}")  # an @agentmail.to address

# read emails exactly as with the default provider
emails = persona.emails(limit=10)
for email in emails:
    print(email.subject)

# deleting the persona also deletes its AgentMail inbox
persona.delete()
```

```typescript tab=TypeScript file=agentmail_persona.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const persona = client.Persona({ email_provider: "agentmail" });
await persona.create();
try {
  console.log(persona.info.email);
  for (const email of await persona.emails({ limit: 10 })) {
    console.log(email.subject);
  }
} finally {
  await persona.delete();
}
```

```bash tab=cURL
# create a persona with an AgentMail inbox
curl -X POST https://api.notte.cc/personas/create \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"email_provider": "agentmail"}'

# read the persona's emails
curl "https://api.notte.cc/personas/YOUR_PERSONA_ID/emails?limit=10" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

The persona response includes `email_provider`, so you can check which inbox a persona uses.

## Read verification emails

Read the inbox in your own code, for example to pull out a verification code or link:

```python file=agentmail_read_emails.py
import datetime as dt
import re

from notte_sdk import NotteClient

client = NotteClient()
persona = client.Persona("<your-persona-id>")

# unread emails received in the last 10 minutes
emails = persona.emails(only_unread=True, limit=10, timedelta=dt.timedelta(minutes=10))

for email in emails:
    print(f"{email.created_at} {email.sender_email}: {email.subject}")
    # pull a 6-digit verification code out of the body, if there is one
    match = re.search(r"\b\d{6}\b", email.text_content or "")
    if match:
        print(f"Verification code: {match.group()}")
    # verification links found in the body
    print(email.links())
```

Each email has the subject, sender, timestamp, and text and HTML bodies. `email.links()` returns the URLs in the text body.

## Limits

- AgentMail inboxes only receive. Personas cannot send email.
- Deleting the persona also deletes its AgentMail inbox.

## Check that it worked

The first program prints an address that ends in `@agentmail.to`. Send a test email to it, and it appears in `persona.emails()`.
