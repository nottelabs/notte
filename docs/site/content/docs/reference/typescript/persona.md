---
title: "Persona"
description: "Create personas and read their messages from TypeScript."
type: reference
reviewed: 2026-12-08
related:
  - reference/typescript
  - reference/api
  - get-started/code
---
Self-service identities for web automation (account creation, 2FA, etc.)

Notte Personas provide automated identity management for browser workflows, enabling account creation,
handle two-factor authentication, and interact with web platforms without manual intervention.

Notte Personas come with complete digital identities:

* Unique Email Address: Dedicated mailbox for each persona with full email management
* Phone Number: SMS-capable phone number for verification and 2FA
* Credential Vault: Optional secure storage for passwords and authentication tokens
* Automated Communication: Built-in email and SMS reading capabilities
* 2FA Support: Seamless handling of two-factor authentication flows

## Create NottePersona

Use [NotteClient.Persona](/docs/reference/typescript#available-tooling) to create this object from your configured client.

```typescript
client.Persona(options?: PersonaConstructor): NottePersona;
```

- **`options`** (`PersonaConstructor`)

## Related types

* [PersonaConstructor](/docs/reference/typescript/types#personaconstructor)

## Usage

* [delete](/docs/reference/typescript/persona#delete): Delete the persona from the notte console
* [addCredentials](/docs/reference/typescript/persona#addcredentials): Add credentials to the persona (generates a password and stores it in the vault)
* [emails](/docs/reference/typescript/persona#emails): Read recent emails sent to the persona
* [sms](/docs/reference/typescript/persona#sms): Read recent SMS messages sent to the persona

**Direct constructor reference**
>
> ```typescript
> new NottePersona(client: NotteClient, options?: PersonaConstructor): NottePersona;
> ```
>
> **client** `NotteClient` *required*
>
> **options** `PersonaConstructor`
>
> Default:
>
> ```typescript
> {}
> ```
>
> ## Related types
>
> * [PersonaConstructor](/docs/reference/typescript/types#personaconstructor)

**Properties**
>
> ### info
>
> ```typescript
> info: PersonaResponse
> ```
>
> Get persona info
>
> ### vault
>
> ```typescript
> vault: NotteVault
> ```
>
> Get vault (cached property equivalent)
>
> ### hasVault
>
> ```typescript
> hasVault: boolean
> ```
>
> Check if persona has a vault
>
> ### personaId
>
> ```typescript
> personaId: string
> ```
>
> Get persona ID
>
> ### email
>
> ```typescript
> email: string
> ```
>
> Public, human-readable email address of the persona
>
> ### internalEmail
>
> ```typescript
> internalEmail: string
> ```
>
> Internal UUID-backed mailbox address of the persona

## addCredentials

Add credentials to the persona (generates a password and stores it in the vault)

```typescript
NottePersona.addCredentials(url: string): Promise<void>;
```

### Parameters

- **`url`** (`string`, required)

### Returns

```typescript
Promise<void>
```

## delete

Delete the persona from the notte console

```typescript
NottePersona.delete(): Promise<DeletePersonaResponse>;
```

### Returns

```typescript
Promise<DeletePersonaResponse>
```

### Related types

* [DeletePersonaResponse](/docs/reference/typescript/types#deletepersonaresponse)

## emails

Read recent emails sent to the persona

```typescript
NottePersona.emails(options?: MessageReadOptions): Promise<EmailResponse[]>;
```

### Parameters

- **`options`** (`MessageReadOptions`)

### Returns

```typescript
Promise<EmailResponse[]>
```

### Related types

* [EmailResponse](/docs/reference/typescript/types#emailresponse)
* [MessageReadOptions](/docs/reference/typescript/types#messagereadoptions)

## sms

Read recent SMS messages sent to the persona

```typescript
NottePersona.sms(options?: MessageReadOptions): Promise<SmsResponse[]>;
```

### Parameters

- **`options`** (`MessageReadOptions`)

### Returns

```typescript
Promise<SmsResponse[]>
```

### Related types

* [MessageReadOptions](/docs/reference/typescript/types#messagereadoptions)
* [SmsResponse](/docs/reference/typescript/types#smsresponse)
