---
title: "Vaults API"
description: "Create vaults and manage the credentials and cards that sessions can use."
type: reference
reviewed: 2026-12-08
readFirst:
  - reference/api
related:
  - reference/api
  - logins/vaults
  - logins/credentials
  - reference/errors
---
Create vaults and manage the credentials and cards that sessions can use. For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).

## Endpoints

| Method | Path | Description |
| - | - | - |
| GET | `/vaults` | [List vaults](#list-vaults) |
| POST | `/vaults/create` | [Create vault](#create-vault) |
| GET | `/vaults/{vault_id}` | [List vault credentials](#list-vault-credentials) |
| PATCH | `/vaults/{vault_id}` | [Update vault](#update-vault) |
| DELETE | `/vaults/{vault_id}` | [Delete vault](#delete-vault) |
| GET | `/vaults/{vault_id}/card` | [Get vault credit card](#get-vault-credit-card) |
| POST | `/vaults/{vault_id}/card` | [Set vault credit card](#set-vault-credit-card) |
| DELETE | `/vaults/{vault_id}/card` | [Delete vault credit card](#delete-vault-credit-card) |
| GET | `/vaults/{vault_id}/credentials` | [Get vault credentials](#get-vault-credentials) |
| POST | `/vaults/{vault_id}/credentials` | [Add vault credentials](#add-vault-credentials) |
| DELETE | `/vaults/{vault_id}/credentials` | [Delete vault credentials](#delete-vault-credentials) |

## List vaults

`GET /vaults`

List vaults pertaining to the user

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `page` | integer | No | Page number Default `1`. |
| `page_size` | integer | No | Number of items per page Default `10`. |
| `only_active` | boolean | No | Whether to only return active sessions Default `true`. |
| `only_current_token` | boolean | No | Whether to only return sessions for the current token (apikey) Default `false`. |
| `include_system` | boolean | No | Whether to include internal system sessions Default `true`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `items` | object[] |  |
| `page` | integer |  |
| `page_size` | integer |  |
| `has_next` | boolean |  |
| `has_previous` | boolean |  |

```bash tab=cURL
curl -X GET "https://api.notte.cc/vaults" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = "https://api.notte.cc/vaults"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = "https://api.notte.cc/vaults";
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "items": [
    {
      "name": "<string>",
      "created_at": "2026-01-01T00:00:00Z",
      "vault_id": "<string>",
      "for_persona": false
    }
  ],
  "page": 1,
  "page_size": 1,
  "has_next": true,
  "has_previous": true
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "query",
        "page"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Create vault

`POST /vaults/create`

Create a vault for storing card / credentials

This vault can only be accessed by the user & api key that created it.
Keep the vault id secret and store it safely. It will only be displayed once.

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `name` | string | No | Name of the vault Default `default`. |

**Response**

| Field | Type | Description |
| - | - | - |
| `name` | string |  |
| `created_at` | string |  |
| `vault_id` | string |  |
| `for_persona` | boolean | Default `false`. |

```bash tab=cURL
curl -X POST "https://api.notte.cc/vaults/create" \
-H "Authorization: Bearer $NOTTE_API_KEY" \
-H "Content-Type: application/json" \
-d '{
"name": "default"
}'
```

```python tab=Python
from notte_sdk import NotteClient

notte = NotteClient()
vault = notte.Vault(name="default")
print(vault.vault_id)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();
const vault = await notte.vaults.create({ name: "default" });
console.log(vault.vault_id);
```

**Example response**

```json tab=200
{
  "name": "<string>",
  "created_at": "2026-01-01T00:00:00Z",
  "vault_id": "<string>",
  "for_persona": false
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "name"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## List vault credentials

`GET /vaults/{vault_id}`

List all credentials from vault

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `vault_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `credentials` | object[] | URLs for which we hold credentials |

```bash tab=cURL
curl -X GET "https://api.notte.cc/vaults/$VAULT_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/vaults/{os.environ['VAULT_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/vaults/${process.env.VAULT_ID}`;
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "credentials": [
    {
      "username": null,
      "email": null,
      "url": "<string>"
    }
  ]
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "vault_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Update vault

`PATCH /vaults/{vault_id}`

Update vault name

Updates the name of an existing vault. The name must be between 3 and 50 characters
and can only contain letters, numbers, spaces, hyphens, and underscores.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `vault_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `name` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `name` | string |  |
| `created_at` | string |  |
| `vault_id` | string |  |
| `for_persona` | boolean | Default `false`. |

```bash tab=cURL
curl -X PATCH "https://api.notte.cc/vaults/$VAULT_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name": "..."}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/vaults/{os.environ['VAULT_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'name': '...'}
response = requests.patch(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/vaults/${process.env.VAULT_ID}`;
const response = await fetch(url, {
  method: "PATCH",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"name": "..."}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "name": "<string>",
  "created_at": "2026-01-01T00:00:00Z",
  "vault_id": "<string>",
  "for_persona": false
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "name"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete vault

`DELETE /vaults/{vault_id}`

Delete provided vault

> All credentials and credit cards stored in the vault will be deleted.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `vault_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | Status of the deletion One of `success`, `failure`. |
| `message` | string | Message of the deletion Default `Vault deleted successfully`. |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/vaults/$VAULT_ID" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/vaults/{os.environ['VAULT_ID']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.delete(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/vaults/${process.env.VAULT_ID}`;
const response = await fetch(url, {
  method: "DELETE",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "status": "success",
  "message": "Vault deleted successfully"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "vault_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Get vault credit card

`GET /vaults/{vault_id}/card`

Get stored credit card from the vault

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `vault_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `credit_card` | object | Dictionary type for storing credit card information. Args: card_holder_name: The name of the credit card holder as it appears on the card card_number: The credit card number card_cvv: The 3 or 4 digit CVV security code on the back of the card card_full_expiration: The card's expiration date in MM/YY or MM/YYYY format |

```bash tab=cURL
curl -X GET "https://api.notte.cc/vaults/$VAULT_ID/card" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/vaults/{os.environ['VAULT_ID']}/card"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.get(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/vaults/${process.env.VAULT_ID}/card`;
const response = await fetch(url, {
  method: "GET",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "credit_card": {
    "card_holder_name": "<string>",
    "card_number": "<string>",
    "card_cvv": "<string>",
    "card_full_expiration": "<string>"
  }
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "vault_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Set vault credit card

`POST /vaults/{vault_id}/card`

Store a credit card within the vault

All credit card details are encrypted and only you can access them.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `vault_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `credit_card` | object | Yes | Dictionary type for storing credit card information. Args: card_holder_name: The name of the credit card holder as it appears on the card card_number: The credit card number card_cvv: The 3 or 4 digit CVV security code on the back of the card card_full_expiration: The card's expiration date in MM/YY or MM/YYYY format |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | Status of the created credit card |

```bash tab=cURL
curl -X POST "https://api.notte.cc/vaults/$VAULT_ID/card" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"credit_card": {"card_holder_name": "...", "card_number": "...", "card_cvv": "...", "card_full_expiration": "..."}}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/vaults/{os.environ['VAULT_ID']}/card"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'credit_card': {'card_holder_name': '...', 'card_number': '...', 'card_cvv': '...', 'card_full_expiration': '...'}}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/vaults/${process.env.VAULT_ID}/card`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"credit_card": {"card_holder_name": "...", "card_number": "...", "card_cvv": "...", "card_full_expiration": "..."}}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "status": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "credit_card"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete vault credit card

`DELETE /vaults/{vault_id}/card`

Delete credit card from vault

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `vault_id` | string | Yes |  |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | Status of the deletion One of `success`, `failure`. |
| `message` | string | Message of the deletion Default `Credit card deleted successfully`. |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/vaults/$VAULT_ID/card" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/vaults/{os.environ['VAULT_ID']}/card"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.delete(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/vaults/${process.env.VAULT_ID}/card`;
const response = await fetch(url, {
  method: "DELETE",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "status": "success",
  "message": "Credit card deleted successfully"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "vault_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Get vault credentials

`GET /vaults/{vault_id}/credentials`

Get stored credentials for provided url

Only the root domain of the url is matching against the credentials. I.e

```python
url = "https://www.github.com/login"
```
will be used to match any request for `*.github.com/*` (subdomains are also matching).

> **Note:** credentials are encrypted and only you can access them.

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `vault_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `url` | string | Yes | URL upon which to get credentials |

**Response**

| Field | Type | Description |
| - | - | - |
| `credentials` | object | Dictionary type for storing login credentials. At least one of email or username must be provided, but not both. Password is required. MFA secret is optional. Args: email: The email address used for login. Cannot be used with username. username: The username used for login. Cannot be used with email. password: The password for the account. Required. mfa_secret: Optional MFA/2FA secret key for generating one-time codes. |

```bash tab=cURL
curl -G "https://api.notte.cc/vaults/$vault_id/credentials" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  --data-urlencode "url=https://www.google.com"
```

```python tab=Python
from notte_sdk import NotteClient

notte = NotteClient()
# retrieve an existing vault
vault = notte.Vault("<vault_id>")
creds = vault.get_credentials(
    url="https://www.google.com"
)
if creds is None:
    raise ValueError()
print(creds.get("email"), creds["password"])
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const notte = new NotteClient();
// retrieve an existing vault
const vault = notte.Vault({ vault_id: "<vault_id>" });
const creds = await vault.getCredentials(
  "https://www.google.com"
);
if (!creds) {
  throw new Error("No credentials found");
}
console.log(creds.email, creds.password);
```

**Example response**

```json tab=200
{
  "credentials": {
    "email": "<string>",
    "username": "<string>",
    "password": "<string>",
    "mfa_secret": "<string>"
  }
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "vault_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Add vault credentials

`POST /vaults/{vault_id}/credentials`

Add credentials to the vault for a specific url

Only the root domain of the url is matching against the credentials. I.e

```python
url = "https://www.github.com/login"
```
will be used to match any request for `*.github.com/*` (subdomains are also matching).

> **Note:** credentials are encrypted and only you can access them.

Credentials include:
    - username: if no email defined
    - email: if no username defined
    - password: the password to store
    - mfa_secret: optional, the mfa secret to store

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `vault_id` | string | Yes |  |

**Request body**

| Name | Type | Required | Description |
| - | - | - | - |
| `url` | string | Yes |  |
| `credentials` | object | Yes | Dictionary type for storing login credentials. At least one of email or username must be provided, but not both. Password is required. MFA secret is optional. Args: email: The email address used for login. Cannot be used with username. username: The username used for login. Cannot be used with email. password: The password for the account. Required. mfa_secret: Optional MFA/2FA secret key for generating one-time codes. |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | Status of the created credentials |

```bash tab=cURL
curl -X POST "https://api.notte.cc/vaults/$VAULT_ID/credentials" \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"url": "...", "credentials": {"password": "..."}}'
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/vaults/{os.environ['VAULT_ID']}/credentials"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
    "Content-Type": "application/json",
}
body = {'url': '...', 'credentials': {'password': '...'}}
response = requests.post(url, headers=headers, json=body)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/vaults/${process.env.VAULT_ID}/credentials`;
const response = await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({"url": "...", "credentials": {"password": "..."}}),
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "status": "<string>"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "body",
        "url"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```

## Delete vault credentials

`DELETE /vaults/{vault_id}/credentials`

Delete stored credentials at url

**Path parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `vault_id` | string | Yes |  |

**Query parameters**

| Name | Type | Required | Description |
| - | - | - | - |
| `url` | string | Yes | URL upon which to get credentials |

**Response**

| Field | Type | Description |
| - | - | - |
| `status` | string | Status of the deletion One of `success`, `failure`. |
| `message` | string | Message of the deletion Default `Credentials deleted successfully`. |

```bash tab=cURL
curl -X DELETE "https://api.notte.cc/vaults/$VAULT_ID/credentials?url=$URL" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

```python tab=Python
import os
import requests

url = f"https://api.notte.cc/vaults/{os.environ['VAULT_ID']}/credentials?url={os.environ['URL']}"
headers = {
    "Authorization": f"Bearer {os.environ['NOTTE_API_KEY']}",
}
response = requests.delete(url, headers=headers)
response.raise_for_status()
print(response.text)
```

```typescript tab=TypeScript
const url = `https://api.notte.cc/vaults/${process.env.VAULT_ID}/credentials?url=${process.env.URL}`;
const response = await fetch(url, {
  method: "DELETE",
  headers: {
    "Authorization": `Bearer ${process.env.NOTTE_API_KEY}`,
  },
});
if (!response.ok) throw new Error(await response.text());
console.log(await response.text());
```

**Example response**

```json tab=200
{
  "status": "success",
  "message": "Credentials deleted successfully"
}
```

```json tab=422
{
  "detail": [
    {
      "loc": [
        "path",
        "vault_id"
      ],
      "msg": "Invalid input",
      "type": "value_error"
    }
  ]
}
```
