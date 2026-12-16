---
title: Roles and permissions
description: "Choose who can invite teammates, change roles and remove organization members."
type: guide
reviewed: 2026-12-13
related:
  - account/organizations
  - account/api-keys
  - production/multi-tenant
---

An organization role controls what a person can do in the Console. An [access token scope](/docs/get-started/access-tokens#choose-a-scope) controls which API routes a process can call. Review both when granting access.

## Membership permissions

| Action in Settings → Members | Owner | Admin | Member |
| - | - | - | - |
| View the member list | Yes | Yes | Yes |
| Invite a member or admin | Yes | Yes | No |
| View or revoke pending invitations | Yes | Yes | No |
| Change a non-owner between Admin and Member | Yes | Yes | No |
| Remove a non-owner | Yes | Yes | No |

The owner has no role-change or removal menu on this page. Invitations offer **Member** and **Admin**.

## Who can copy API keys?

The creator of a named organization key, an admin or the owner can copy it. Membership alone does not let someone copy another person’s key. Nobody can copy the organization’s default key. See [key rotation](/docs/account/api-keys#rotate-a-key).

## Change someone’s role

In the correct organization, open **Settings → Members**. Use the person’s actions menu and choose **Make Admin** to grant membership management or **Remove Admin** to return them to Member. Check the role shown beside their name.

Removing admin rights keeps the person in the organization. To end access, [remove their membership](/docs/account/organizations#offboard-a-teammate) and review shared credentials separately.
