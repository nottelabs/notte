---
title: "Persona"
description: "Create personas, phone numbers and credentials, and read their emails and SMS from Python."
type: reference
reviewed: 2026-12-08
related:
  - reference/python
  - reference/api
  - get-started/code
---
Self-service identities for web automation (account creation, 2FA,etc.)

Notte Personas provide automated identity management for AI agents, enabling them to create accounts, handle two-factor authentication, and interact with web platforms without manual intervention.

You can create and manage your personas as follows:

```python file=personas.py
import datetime as dt

from notte_sdk.client import NotteClient

client = NotteClient()

persona = client.Persona(create_vault=True)
print(f"Persona email: {persona.info.email}")

# add a credential to the persona: password is generated automatically and email is the persona's email
persona.add_credentials(url="https://github.com/")

# read recent emails
recent_emails = persona.emails(only_unread=True, limit=10, timedelta=dt.timedelta(minutes=5))
print(f"Recent emails: {recent_emails}")

# get your persona in subsequent scripts
same_persona = client.Persona(persona.info.persona_id)
assert same_persona.info == persona.info

# delete the persona when you don't need it anymore
persona.delete()
```

See more operations on vaults:

- [Create phone number](/docs/reference/python/persona#create_number): Create a phone number for your persona

- [Delete phone number](/docs/reference/python/persona#delete_number): Delete a phone number from your persona

- [List sms received](/docs/reference/python/persona#sms): List sms received by your persona

## Parameters

- **`persona_id`** (`str | None`, default `None`)
- **`create_vault`** (`bool`)
- **`create_phone_number`** (`bool`)
- **`email_provider`** (`'notte' | 'agentmail' | 'resend'`)
- **`name`** (`str | None`)
- **`email_domain`** (`str | None`)

## add_credentials

Add credentials to the persona (generates a password and stores it in the vault)

### Parameters

- **`url`** (`str`, required)

### Returns

`None`

## create_number

Create a phone number to the persona

```python
persona = notte.Persona("<your-persona-id>")
persona.create_number()
```

### Parameters

### Returns

[`CreatePhoneNumberResponse`](/docs/reference/python/types#createphonenumberresponse)

## delete

Delete the persona from the notte console

```python
persona = notte.Persona("<your-persona-id>")
persona.delete()
```

### Returns

`None`

## delete_number

Delete the phone number from the persona

```python
persona = notte.Persona("<your-persona-id>")
persona.delete_number()
```

### Returns

[`DeletePhoneNumberResponse`](/docs/reference/python/types#deletephonenumberresponse)

## emails

Read recent emails sent to the persona

```python
persona = notte.Persona("<your-persona-id>")
emails = persona.emails()
```

You can also filter the emails by using the `only_unread` parameter.

```python
emails = persona.emails(only_unread=True)
```

Be careful once emails are listed, they are considered read.

Use the `limit` and/or `timedelta` parameters to limit the number of emails returned

### Parameters

- **`limit`** (`int`): Max number of emails to return
- **`timedelta`** (`datetime.timedelta | None`): Return only emails that are not older than `timedelta`
- **`only_unread`** (`bool`)
- **`mark_read`** (`bool`)

### Returns

`Sequence`\[[`EmailResponse`](/docs/reference/python/types#emailresponse)]

## sms

Read recent sms messages sent to the persona

```python
persona = notte.Persona("<your-persona-id>")
sms = persona.sms()
```

You can also filter the sms by using the `only_unread` parameter.

```python
sms = persona.sms(only_unread=True)
```

Be careful once sms are listed, they are considered read.

Use the `limit` and/or `timedelta` parameters to limit the number of sms returned

### Parameters

- **`limit`** (`int`): Max number of emails to return
- **`timedelta`** (`datetime.timedelta | None`): Return only emails that are not older than `timedelta`
- **`only_unread`** (`bool`)
- **`mark_read`** (`bool`)

### Returns

`Sequence`\[[`SMSResponse`](/docs/reference/python/types#smsresponse)]
