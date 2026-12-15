# @sniptest filename=indexed_db_profile.py
# @sniptest show=1-25
from notte_sdk import NotteClient
from notte_sdk.types import ProfileIndexedDbRule

client = NotteClient()

profile = client.profiles.create(name="example-login")

# Sign in once. The site keeps its login in the IndexedDB database "auth":
# name it in indexed_db, and persist=True saves it into the profile when the session ends.
with client.Session(
    profile={
        "id": profile.profile_id,
        "persist": True,
        "indexed_db": [
            ProfileIndexedDbRule(origin="https://example.com", database="auth", stores=["session"]),
        ],
    }
) as session:
    session.execute(type="goto", url="https://example.com")
    # ... log in ...

# Later sessions load the profile, IndexedDB included, before the site's own code runs
with client.Session(profile={"id": profile.profile_id}) as session:
    session.execute(type="goto", url="https://example.com")
    # ... already signed in ...

_ = client.profiles.delete(profile.profile_id)
