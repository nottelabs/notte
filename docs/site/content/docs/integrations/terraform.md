---
title: Terraform
description: Manage Notte browser profiles as Terraform resources with the Notte provider.
type: guide
reviewed: 2026-12-08
readFirst:
  - logins/profiles
related:
  - integrations
  - logins/profiles
  - reference/api/profiles
---

The Notte Terraform provider in [`integrations/terraform-provider-notte`](https://github.com/nottelabs/notte/tree/main/integrations/terraform-provider-notte) manages [profiles](/docs/logins/profiles) as `notte_profile` resources. It supports creation, import, drift detection and deletion.

> [!NOTE]
> The provider is distributed as source. It is not published to the Terraform Registry.

## Before you begin

You need:

- Go 1.27.2 or later and Terraform 1.16.6.
- A Notte API key in `NOTTE_API_KEY`, from the [API keys page](https://console.notte.cc/apikeys).

Clone the [Notte repository](https://github.com/nottelabs/notte), build the provider, and set up a local development override as its README describes.

## Manage a profile

Use the `notte_profile` configuration included with the provider. Review the plan through your usual change process before you apply it, then use the profile's ID in your browser automation.

To bring an existing profile under Terraform, import it by its ID.

Changing a profile's name replaces the profile and removes its saved browser state. To protect an important profile, set `lifecycle.prevent_destroy`.

## What the provider manages

- Profiles only. Project and browser pool resources, and updates to profile metadata, are not supported.
- Not cookies or browser storage. Your browser automation writes those, and they are not Terraform attributes.

## Check that it worked

After `terraform apply`, the profile appears in your profile list with the name from your configuration. `terraform plan` shows no changes until someone changes the profile outside Terraform.
