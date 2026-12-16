# EmailVerificationReadAction

```typescript
export type EmailVerificationReadAction = {
    /**
     * Type
     */
    type?: 'email_verification_read';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Mailbox Id
     *
     * Workspace mailbox connection to read the verification email from
     */
    mailbox_id: string;
    /**
     * Sender Domain
     *
     * Sender domain to search, such as example.com
     */
    sender_domain: string;
    /**
     * Max Age Seconds
     *
     * Maximum age of the verification email in seconds
     */
    max_age_seconds?: number;
};
```

## Fields
- **`type`** (`"email_verification_read" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`mailbox_id`** (`string`, required) — Workspace mailbox connection to read the verification email from
- **`sender_domain`** (`string`, required) — Sender domain to search, such as example.com
- **`max_age_seconds`** (`number | undefined`) — Maximum age of the verification email in seconds
