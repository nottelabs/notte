---
title: "Vault"
description: "Create vaults and manage credentials from TypeScript."
type: reference
reviewed: 2026-12-08
related:
  - reference/typescript
  - reference/api
  - get-started/code
---
Use `NotteVault` to retrieve stored credentials.

The remote vault is created lazily on the first API operation so local-only
helpers such as `generatePassword()` stay side-effect free. Every API
failure rejects with a `NotteAPIError`, including server-side validation
failures (422 for invalid URLs, credentials, or MFA secrets).
// pragma: allowlist secret

```typescript
const vault = client.Vault({ name: 'My vault' });
await vault.addCredentials('https://github.com/', { email: 'me@example.org', password: 'secret' }); // pragma: allowlist secret
const credentials = await vault.getCredentials('https://github.com/login');
await vault.stop(); // deletes the vault and every credential it holds
```

## Create NotteVault

Use [NotteClient.Vault](/docs/reference/typescript#available-tooling) to create this object from your configured client.

```typescript
client.Vault(options?: VaultConstructor): NotteVault;
```

- **`options`** (`VaultConstructor`)

## Related types

* [VaultConstructor](/docs/reference/typescript/types#vaultconstructor)

## Usage

* [addCredentials](/docs/reference/typescript/vault#addcredentials): Add or update the credentials stored for a website. Values are sent as supplied; the API validates credentials and reduces the URL to its root domain (`https://github.com/login` → `github.com`).
* [getCredentials](/docs/reference/typescript/vault#getcredentials): Get the credentials stored for a website. Rejects with a `NotteAPIError` when the vault holds no credentials for that domain.
* [deleteCredentials](/docs/reference/typescript/vault#deletecredentials): Delete the credentials stored for a website.
* [listCredentials](/docs/reference/typescript/vault#listcredentials): List the websites the vault holds credentials for. Passwords are never returned.
* [generatePassword](/docs/reference/typescript/vault#generatepassword): Generate a secure random password. The result always contains a lowercase letter, an uppercase letter and a digit, plus a special character unless `includeSpecialChars` is false.
* [hasCredential](/docs/reference/typescript/vault#hascredential): Check whether the vault holds credentials for a website. Never rejects for a missing credential.

**Direct constructor reference**
>
> ```typescript
> new NotteVault(client: NotteClient, options?: VaultConstructor): NotteVault;
> ```
>
> **client** `NotteClient` *required*
>
> **options** `VaultConstructor`
>
> Default:
>
> ```typescript
> {}
> ```
>
> ## Related types
>
> * [VaultConstructor](/docs/reference/typescript/types#vaultconstructor)

**Properties**
>
> ### vaultId
>
> ```typescript
> vaultId: string
> ```
>
> ID of the remote vault. Throws until the first API operation has created or verified it.

## addCredentials

Add or update the credentials stored for a website. Values are sent as
supplied; the API validates credentials and reduces the URL to its root
domain (`https://github.com/login` → `github.com`).

```typescript
await vault.addCredentials('https://github.com/', {
  email: 'me@example.org',
  password: 'secret', // pragma: allowlist secret
  mfa_secret: 'JBSWY3DPEHPK3PXP', // pragma: allowlist secret
});
```

```typescript
NotteVault.addCredentials(url: string, credentials: CredentialsDictInput): Promise<void>;
```

### Parameters

- **`url`** (`string`, required)
- **`credentials`** (`CredentialsDictInput`, required)

### Returns

```typescript
Promise<void>
```

### Related types

* [CredentialsDictInput](/docs/reference/typescript/types#credentialsdictinput)

## deleteCredentials

Delete the credentials stored for a website.

```typescript
await vault.deleteCredentials('https://github.com/');
```

```typescript
NotteVault.deleteCredentials(url: string): Promise<void>;
```

### Parameters

- **`url`** (`string`, required)

### Returns

```typescript
Promise<void>
```

## generatePassword

Generate a secure random password. The result always contains a lowercase letter, an
uppercase letter and a digit, plus a special character unless
`includeSpecialChars` is false.

```typescript
const password = vault.generatePassword(24);
```

```typescript
NotteVault.generatePassword(length?: number, includeSpecialChars?: boolean): string;
```

### Parameters

- **`length`** (`number`): Default:

```typescript
20
```

- **`includeSpecialChars`** (`boolean`): Default:

```typescript
true
```

### Returns

```typescript
string
```

## getCredentials

Get the credentials stored for a website. Rejects with a `NotteAPIError`
when the vault holds no credentials for that domain.

```typescript
const { email, password } = await vault.getCredentials('https://github.com/login');
```

```typescript
NotteVault.getCredentials(url: string): Promise<CredentialsDictOutput>;
```

### Parameters

- **`url`** (`string`, required)

### Returns

```typescript
Promise<CredentialsDictOutput>
```

### Related types

* [CredentialsDictOutput](/docs/reference/typescript/types#credentialsdictoutput)

## hasCredential

Check whether the vault holds credentials for a website, the counterpart
of `BaseVault.has_credential`. Never rejects for a missing credential.

```typescript
if (!(await vault.hasCredential('https://github.com/'))) {
  await vault.addCredentialsFromEnv('https://github.com/');
}
```

```typescript
NotteVault.hasCredential(url: string): Promise<boolean>;
```

### Parameters

- **`url`** (`string`, required)

### Returns

```typescript
Promise<boolean>
```

## listCredentials

List the websites the vault holds credentials for. Passwords are never returned.

```typescript
const credentials = await vault.listCredentials();
console.log(credentials.map(c => c.url));
```

```typescript
NotteVault.listCredentials(): Promise<Credential[]>;
```

### Returns

```typescript
Promise<Credential[]>
```

### Related types

* [Credential](/docs/reference/typescript/types#credential)
