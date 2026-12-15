---
title: Personas
description: Give an automation its own identity, with an email inbox, an optional phone number and an optional vault, to create accounts and pass email or SMS verification.
type: guide
reviewed: 2026-12-08
readFirst:
  - logins/browser-state
related:
  - logins/vaults
  - integrations/agentmail
  - reference/python/persona
  - cli/personas
---

A persona is a digital identity for an automation: a name, a dedicated email inbox, an optional SMS-capable phone number and an optional [vault](/docs/logins/vaults). A session fills sign-up forms with the persona's details, and your code reads the persona's emails and SMS messages to finish verification and 2FA steps without a person forwarding codes. Use a persona when an automation creates accounts. [Browser state](/docs/logins/browser-state) compares it with profiles, vaults and Managed Auth.

A persona has these attributes:

| Field | Example |
| - | - |
| Name | David Mason |
| Email | `david.smith@mail-sand.com` |
| Phone number | `+1234567890` |
| Vault ID | `21e75bga-1e3f-4389-a034-9aaa62d1f355` |
| Persona ID | `ab9ec497-8e49-49ab-9af7-cc04a95a0613` |

A typical flow:

1. Fill the registration form with the persona's details.
2. Read the verification email in the persona's inbox.
3. Read an SMS 2FA code on the persona's phone number.
4. Store the generated password in the persona's vault for later sessions.

Personas suit SaaS sign-ups, e-commerce and marketplace accounts, social media profiles, KYC and account opening, and test accounts for QA. Each persona runs in isolation, its communication channels are encrypted, and its activity has an audit trail.

Use personas only in line with the terms of service of the platforms your agents use, and with applicable regulations.

![How a persona connects a browser to its inbox and phone](/persona-workflow.png)

[Watch the persona walkthrough](https://www.youtube.com/watch?v=Lrb6We5-dsg)

## Before you begin

You need an active Notte account. Each persona adds charges for its email and phone services. Put your API key in `NOTTE_API_KEY`, and install the SDK for your language.

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

## Create and use a persona

Create a persona, optionally with a vault (`create_vault=True`). `add_credentials()` generates a password and stores it in the vault, with the persona's email as the login.

```python tab=Python file=personas.py
import datetime as dt

from notte_sdk import NotteClient

client = NotteClient()

persona = client.Persona(create_vault=True)
print(f"Persona email: {persona.info.email}")

# Add a login for a site: the password is generated, the email is the persona's
persona.add_credentials(url="https://github.com/")

# Read recent emails
recent_emails = persona.emails(only_unread=True, limit=10, timedelta=dt.timedelta(minutes=5))
print(f"Recent emails: {recent_emails}")

# Open the same persona in a later script
same_persona = client.Persona(persona.info.persona_id)
assert same_persona.info == persona.info

# Delete the persona when you no longer need it
persona.delete()
```

```typescript tab=TypeScript file=personas.ts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();
const persona = client.Persona({ create_vault: true });
await persona.create();
try {
  console.log(persona.info.email);
  await persona.addCredentials("https://github.com/");
  const emails = await persona.emails({ only_unread: true, limit: 10, timedelta: "PT5M" });
  console.log(emails);
  const saved = client.Persona({ persona_id: persona.info.persona_id });
  await saved.start();
  console.log(saved.info.email);
} finally {
  await persona.delete();
}
```

```bash tab=cURL
curl -X POST https://api.notte.cc/personas/create \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"create_vault": true}'
```

Over the API, `POST /personas/create` also takes `create_phone_number` to give the persona a phone number, `name`, and `email_domain`, the domain of the email address for the `notte` provider. Another domain must be one Notte has enabled; other values are refused with the list of allowed ones.

Read SMS messages with `persona.sms()`, or `GET /personas/{persona_id}/sms`. With a vault, start sessions with `vault_id=persona.vault.vault_id` so they sign in with the persona's stored logins.

## Choose an email provider

Each persona gets an inbox from an email provider, chosen with `email_provider` when you create it:

| `email_provider` | Inbox |
| - | - |
| `notte` (default) | A Notte mailbox, the inbox personas have always had |
| `agentmail` | An inbox from [AgentMail](https://agentmail.to), an email inbox API for AI agents, on an `@agentmail.to` address |
| `resend` | An address on Notte's [Resend](https://resend.com) receiving domain |

```python tab=Python file=agentmail_persona.py
from notte_sdk import NotteClient

client = NotteClient()

# email_provider defaults to "notte"; "agentmail" gives the persona an AgentMail inbox
persona = client.Persona(email_provider="agentmail")
print(f"Persona email: {persona.info.email}")  # an @agentmail.to address

# Read emails exactly as with the default provider
for email in persona.emails(limit=10):
    print(email.subject)

# Deleting the persona also deletes its AgentMail inbox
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
# Create a persona with an AgentMail inbox
curl -X POST https://api.notte.cc/personas/create \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"email_provider": "agentmail"}'

# Read the persona's emails
curl "https://api.notte.cc/personas/YOUR_PERSONA_ID/emails?limit=10" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

Only the inbox backend and the email address change. Reading emails, vaults, credentials and phone numbers work the same with every provider, and persona responses include the `email_provider` field. Deleting the persona also deletes its AgentMail inbox.

AgentMail and Resend inboxes are receive-only: personas cannot send email. The [AgentMail integration](/docs/integrations/agentmail) has a full sign-up example.

## Check that it worked

The program prints the persona's email address. Send a test email to it, then call `persona.emails(limit=10)`: the email is in the list. The persona also appears in `GET /personas`.

## Troubleshooting

### No emails come back

`only_unread=True` or `timedelta` filtered them out, or the email has not arrived yet. Widen `timedelta`, drop `only_unread`, and read again after a few seconds.

### The persona cannot send email

AgentMail and Resend inboxes are receive-only. Personas read email; they do not send it.

### The site rejects the persona's email address

Some sites block certain email domains. Create the persona with another `email_provider`.
