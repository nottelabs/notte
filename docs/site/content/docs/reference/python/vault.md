---
title: "Vault"
description: "Create vaults and add, list and delete credentials from Python."
type: reference
reviewed: 2026-12-08
related:
  - reference/python
  - reference/api
  - get-started/code
---
Secure credential management made easy

Vaults allow agents to use credentials securely, without making them available to the llms.

```python file=vaults_manual.py
from notte_sdk import NotteClient

client = NotteClient()

# Creating a new vault
vault = client.Vault()

# Add your credentials securely
vault.add_credentials(
    url="https://github.com/",
    email="<your-email>",
    password="<your-password>",
    mfa_secret="<your-mfa-secret>",
)

# remove a credential from the vault
vault.delete_credentials(url="https://github.com/")

# list all credentials in the vault
credentials = vault.list_credentials()
print(credentials)

# delete the vault when you don't need it anymore
vault.delete()

# you can also list your active vaults as follows:
active_vaults = client.vaults.list()
print(active_vaults)
```

See more operations on vaults:

- [Add credentials](/docs/reference/python/vault#add_credentials): Set your login information for a website

- [Fetch credentials](/docs/reference/python/vault#get_credentials): Fetch your login information

- [List credentials](/docs/reference/python/vault#list_credentials): Get websites for which you stored logins

## Parameters

- **`vault_id`** (`str | None`, default `None`)
- **`name`** (`str`)

## add_credentials

Store credentials remotely; invalid input is reported by the API as 422

### Parameters

- **`url`** (`str`, required)
- **`email`** (`NotRequired[str]`, required): The email address used for login. Cannot be used with username.
- **`username`** (`NotRequired[str]`, required): The username used for login. Cannot be used with email.
- **`password`** (`str`, required): The password for the account. Required.
- **`mfa_secret`** (`NotRequired[str]`, required): Optional MFA/2FA secret key for generating one-time codes.

### Returns

`None`

## delete_credentials

Remove credentials for a URL

### Parameters

- **`url`** (`str`, required)

### Returns

`None`

## generate_password

Generate a secure random password

### Parameters

- **`length`** (`int`, default `20`): The desired length of the password (default: 20)
- **`include_special_chars`** (`bool`, default `True`): Whether to include special characters (default: True)

### Returns

`str`:     A secure random password string

### Raises

* `ValueError`: If length is too short to meet security requirements

## get_credentials

Retrieve credentials, resolve MFA codes and track values for redaction

### Parameters

- **`url`** (`str`, required)

### Returns

`CredentialsDict | None`

## list_credentials

List the URLs with stored credentials

### Returns

`list`
