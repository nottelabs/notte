---
title: Profiles
description: Save a session's cookies and web storage as a profile, and start later sessions from it so they stay signed in.
type: guide
reviewed: 2026-12-08
readFirst:
  - logins/browser-state
related:
  - logins/vaults
  - logins/browser-state
  - sessions/configuration
  - sessions/lifecycle
---

Each session starts with a fresh browser by default. A profile saves a session's cookies, local storage and session storage in Notte, the IndexedDB of common sign-in libraries, and the IndexedDB databases you name. A later session that starts from the profile gets the same state, so it stays signed in until the site ends the login. The HTTP cache, history and extensions are not saved. Use a profile when sessions should pick up where the last one stopped. [Browser state](/docs/logins/browser-state) compares profiles with cookies, vaults, personas and Managed Auth.

## Before you begin

Put your API key in `NOTTE_API_KEY`, and install the SDK:

```bash tab=Python
pip install notte-sdk
```

```bash tab=TypeScript
npm install notte-sdk
```

## Create a profile

A new profile is empty. Give it a name that says which account it holds. The response has its `profile_id`, in the form `notte-profile-<16 hex characters>`.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

profile = client.profiles.create(name="github-login")
print(profile.profile_id)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const profile = await client.profiles.create({ name: "github-login" });
console.log(profile.profile_id);
```

```bash tab=cURL
curl -X POST https://api.notte.cc/profiles/create \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name": "github-login"}'
```

## Save a session into a profile

Start the session with `profile` set to the profile's ID and `persist` set to `true`. Notte saves the browser state into the profile when the session stops. This program creates a profile, stores a value in `localStorage` as a stand-in for a login, and stops the session.

```python tab=Python file=save_profile.py
from notte_sdk import NotteClient

client = NotteClient()

profile = client.profiles.create(name="example-login")

with client.Session(profile={"id": profile.profile_id, "persist": True}) as session:
    session.execute(type="goto", url="https://example.com")
    session.evaluate_js("localStorage.setItem('theme', 'dark')")
    # log in here: the cookies and storage are saved when the session stops

print(profile.profile_id)
```

```typescript tab=TypeScript file=save-profile.mts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const profile = await client.profiles.create({ name: "example-login" });

await client.Session({ profile: { id: profile.profile_id, persist: true } }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
  await session.evaluateJs("localStorage.setItem('theme', 'dark')");
  // log in here: the cookies and storage are saved when the session stops
});

console.log(profile.profile_id);
```

```bash tab=cURL
curl -X POST https://api.notte.cc/sessions/start \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"profile": {"id": "notte-profile-0123456789abcdef", "persist": true}}'
```

To sign in with a password without putting it in code, attach a [vault](/docs/logins/vaults) to the same session.

## Save a running session

When you decide to keep the state after the session started, call `save_profile()`. It saves the state now and the session keeps running. Pass `name` to create a new profile, or `profile_id` to overwrite an existing one. With neither, it saves into the profile the session was started with. It works on any session, including one started without a profile or with `persist: false`, and you can call it again later to overwrite the same profile.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

with client.Session() as session:
    session.execute(type="goto", url="https://example.com")
    # ... log in ...
    profile = session.save_profile(name="example-login")
    print(profile.profile_id, profile.persisted_domains)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session().use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
  // ... log in ...
  const profile = await session.saveProfile({ name: "example-login" });
  console.log(profile.profile_id, profile.persisted_domains);
});
```

```bash tab=cURL
curl -X POST https://api.notte.cc/sessions/$SESSION_ID/profile/save \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name": "example-login"}'
```

Saving into an existing profile replaces its cookies, and replaces web storage only for the sites the session opened. `save_profile()` does not change `persist`: a session started with `persist: true` saves again when it stops. From the CLI, run `notte sessions save-profile --session-id <session-id> --name <name>`.

## Save a site's IndexedDB

Some sites keep their login in IndexedDB instead of cookies or local storage. A profile already saves the IndexedDB that common sign-in libraries use: Firebase Auth's `firebaseLocalStorageDb`, and the `persist:` records that redux-persist keeps in `localforage`. For any other site, name the databases to save in `indexed_db`, a list of up to 16 entries:

| Field | Description |
| - | - |
| `origin` | The site's origin, as `location.origin` shows it: `https://app.example.com`. No path. |
| `database` | The database name, as the site opens it. |
| `stores` | Optional. The object stores whose records to keep. The database's other stores are kept empty, so the site still finds them. Without it, every store's records. |
| `keys` | Optional. The keys of the records to keep, each an exact string. Without it, every record. |

Pass it in `profile` when the session starts, with `persist: true`. A session started with `indexed_db` and without `persist: true` is refused with a `422`.

```bash tab=cURL
curl -X POST https://api.notte.cc/sessions/start \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"profile": {"id": "notte-profile-0123456789abcdef", "persist": true,
       "indexed_db": [{"origin": "https://app.example.com", "database": "auth", "stores": ["session"]}]}}'
```

A running save takes `indexed_db` too. Without it, it uses the one the session was started with.

```bash tab=cURL
curl -X POST https://api.notte.cc/sessions/$SESSION_ID/profile/save \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"profile_id": "notte-profile-0123456789abcdef",
       "indexed_db": [{"origin": "https://app.example.com", "database": "auth"}]}'
```

A session that starts from the profile writes the saved databases back before the site's own code runs. It does not need `indexed_db`.

Some IndexedDB data cannot be saved:

- Values that are not JSON: a record that holds a Blob, a Date, a typed array, a Map or a Set is left out.
- Data a site encrypts with a non-extractable `CryptoKey`: the key cannot be read out of the browser, so the saved data cannot be decrypted in another session.
- Passkeys and other device-bound credentials, which stay in the browser that created them.
- A database larger than 1 MiB once saved as JSON.

A save replaces what the profile holds for each site the session opened. Pass the same `indexed_db` to every session that saves into the profile: a save without it leaves out that site's databases.

## Start a session from a profile

Pass the profile's ID without `persist`, or with `persist: false`. The session loads the saved state and leaves the profile unchanged. Several sessions can use the same profile this way at once.

```python tab=Python file=use_profile.py
from notte_sdk import NotteClient

client = NotteClient()

with client.Session(profile={"id": "notte-profile-0123456789abcdef"}) as session:
    session.execute(type="goto", url="https://example.com")
    print(session.evaluate_js("localStorage.getItem('theme')"))
```

```typescript tab=TypeScript file=use-profile.mts
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

await client.Session({ profile: { id: "notte-profile-0123456789abcdef" } }).use(async (session) => {
  await session.execute({ type: "goto", url: "https://example.com" });
  console.log(await session.evaluateJs("localStorage.getItem('theme')"));
});
```

```bash tab=cURL
curl -X POST https://api.notte.cc/sessions/start \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"profile": {"id": "notte-profile-0123456789abcdef"}}'
```

Use `persist: true` here only when the session should refresh the saved login, for example after the site rotated its session cookie.

## Reuse a proxy

To [reuse a residential IP](/docs/stealth/proxies#reuse-an-ip-address), choose a key and [save it on the profile](/docs/reference/api/profiles#set-profile-session-config). The request replaces the saved settings, so include any others you want to keep.

```json
{"proxies": [{"type": "notte", "country": "us", "sticky_session": "account-42"}]}
```

For a fixed IP, go to **Settings → Proxies**. With self-service enabled, owners and admins can select **Add dedicated IP**. Otherwise, choose **More options → Request fixed IPs**.

On the profile, select the IP under **Launch settings → Dedicated IP** and save. To find its ID, [read the saved settings](/docs/reference/api/profiles#get-profile-session-config) and look for `session_config.proxies[0].id`.

## Import state from another browser

To move logins from another provider (such as a Browserbase Context or a Kernel profile) or a local browser, export them with Playwright's `storage_state()` and import them with `profiles.state_set()`. Notte takes local storage as `{origin: {key: value}}`, so convert the lists that `storage_state()` returns.

```python tab=Python
from notte_sdk import NotteClient
from notte_sdk.types import Cookie

client = NotteClient()

# the output of context.storage_state() in Playwright
state = {
    "cookies": [
        {"name": "session_id", "value": "abc123", "domain": "example.com", "path": "/",
         "expires": -1, "httpOnly": True, "secure": True, "sameSite": "Lax"},
    ],
    "origins": [
        {"origin": "https://example.com", "localStorage": [{"name": "theme", "value": "dark"}]},
    ],
}

profile = client.profiles.create(name="imported-login")
imported = client.profiles.state_set(
    profile.profile_id,
    cookies=[Cookie.model_validate(cookie) for cookie in state["cookies"]],
    local_storage={
        origin["origin"]: {item["name"]: item["value"] for item in origin["localStorage"]}
        for origin in state["origins"]
    },
)
print(imported.cookies_count, imported.local_storage_origins)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

// the output of context.storageState() in Playwright
const state = {
  cookies: [
    { name: "session_id", value: "abc123", domain: "example.com", path: "/",
      expires: -1, httpOnly: true, secure: true, sameSite: "Lax" as const },
  ],
  origins: [{ origin: "https://example.com", localStorage: [{ name: "theme", value: "dark" }] }],
};

const profile = await client.profiles.create({ name: "imported-login" });
const imported = await client.profiles.stateSet(profile.profile_id, {
  cookies: state.cookies,
  local_storage: Object.fromEntries(
    state.origins.map((o) => [o.origin, Object.fromEntries(o.localStorage.map((i) => [i.name, i.value]))]),
  ),
});
console.log(imported.cookies_count, imported.local_storage_origins);
```

`mode` defaults to `replace`. Pass `mode="append"` to add to the profile's state. `storage_state()` leaves out session storage: read `sessionStorage` on each origin before you close the old browser and pass it as `session_storage` in the same shape. To import only cookies, use `profiles.cookies_set()` with `source_format="playwright"` or `"chrome"`: it accepts the cookie list as exported.

To import IndexedDB too, export with `storage_state(indexed_db=True)` and send its `origins` list as it is, instead of `local_storage`. Each origin's databases replace what the profile held for that origin, with the limits of [a save](#save-a-sites-indexeddb). The response lists in `indexed_db_origins_not_imported` the origins of which a database or a record was left out.

```python tab=Python
imported = client.profiles.state_set(
    profile.profile_id,
    cookies=[Cookie.model_validate(cookie) for cookie in state["cookies"]],
    origins=state["origins"],  # from context.storage_state(indexed_db=True)
)
print(imported.indexed_db_origins_not_imported)
```

To keep imported IndexedDB through later saves, name its databases in `indexed_db` when sessions save into the profile.

## Manage profiles

List profiles, optionally filtered by name, read one, or delete one you no longer need.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

for profile in client.profiles.list(name="github"):
    print(profile.name, profile.profile_id)

profile = client.profiles.get("notte-profile-0123456789abcdef")
print(profile.persisted_domains, profile.updated_at)

client.profiles.delete("notte-profile-0123456789abcdef")
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const { items } = await client.profiles.list({ name: "github" });
for (const profile of items) console.log(profile.name, profile.profile_id);

const profile = await client.profiles.get("notte-profile-0123456789abcdef");
console.log(profile.persisted_domains, profile.updated_at);

await client.profiles.delete("notte-profile-0123456789abcdef");
```

```bash tab=cURL
curl "https://api.notte.cc/profiles?name=github" \
  -H "Authorization: Bearer $NOTTE_API_KEY"
```

A profile holds live logins. Treat profile IDs as secrets, use one profile per account with a name that says which (such as `github-login`), keep production and development profiles apart, and delete profiles for accounts you no longer automate. Check from time to time that saved logins are still valid.

## Check that it worked

Read the profile after the session stopped. `persisted_domains` lists the sites whose state it holds, and `updated_at` moves forward with each save.

```python tab=Python
from notte_sdk import NotteClient

client = NotteClient()

profile = client.profiles.get("notte-profile-0123456789abcdef")
print(profile.persisted_domains)
```

```typescript tab=TypeScript
import { NotteClient } from "notte-sdk";

const client = new NotteClient();

const profile = await client.profiles.get("notte-profile-0123456789abcdef");
console.log(profile.persisted_domains);
```

Then run the [start-from-a-profile](#start-a-session-from-a-profile) program. It prints `dark`, the value the first session stored. For a real login, open the site in a session started from the profile and check that it shows you signed in.

## Troubleshooting

### The new session is not signed in

The state was not saved, or the site does not keep its login in cookies or web storage. Check `persisted_domains`: if the site is missing, the first session ran without `persist: true` and without `save_profile()`. If the site is listed and the login still fails, it may keep the login in IndexedDB: open the browser's developer tools on the site, find the database under Application > IndexedDB, and name it in [`indexed_db`](#save-a-sites-indexeddb). If the login depends on a non-extractable key or a passkey, a profile cannot carry it: sign in inside the session each time, with a [vault](/docs/logins/vaults).

### The login worked once and then expired

The site ended the login, or it rotated its session cookie while a read-only session used it. Start one session with `persist: true` to save the fresh state, or call `save_profile(profile_id=...)` after the site signs you in again.

### `404` when you start a session or read a profile

The profile ID is wrong, the profile was deleted, or it belongs to another workspace. A profile is only visible to the account that created it. List profiles to find the right ID.

### `save_profile()` fails

The session must still be running. After a session stops, its browser state exists only in a profile it was started with and `persist: true`.

### Validation error from `state_set()`

You posted the raw `storage_state()` output. Convert local storage from lists of `{name, value}` to `{origin: {key: value}}`, as in [Import state from another browser](#import-state-from-another-browser).
