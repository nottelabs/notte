"""Request a contract check using only this public repository's commit statuses."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from typing import Literal, TypedDict, cast, final, overload

CONTEXT = "SDK schema round trip"


class StatusCreator(TypedDict):
    id: int


class Status(TypedDict):
    state: Literal["pending", "success", "failure", "error"]
    context: str
    description: str | None
    creator: StatusCreator | None


class StatusRequest(TypedDict):
    state: Literal["pending"]
    context: str
    description: str


@final
class GitHub:
    def __init__(self, token: str):
        self.token = token
        self.cached: dict[str, tuple[str, list[Status]]] = {}

    @overload
    def request(self, path: str, body: None = None) -> list[Status]: ...

    @overload
    def request(self, path: str, body: StatusRequest) -> Status: ...

    def request(self, path: str, body: StatusRequest | None = None) -> list[Status] | Status:
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json"}
        if body is None and path in self.cached:
            headers["If-None-Match"] = self.cached[path][0]
        request = urllib.request.Request(
            f"https://api.github.com/{path}",
            data=json.dumps(body).encode() if body is not None else None,
            headers=headers,
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                if body is not None:
                    return cast(Status, json.load(response))
                value = cast(list[Status], json.load(response))
                if response.headers.get("ETag"):
                    self.cached[path] = (response.headers["ETag"], value)
                return value
        except urllib.error.HTTPError as error:
            if error.code == 304 and path in self.cached:
                return self.cached[path][1]
            raise RuntimeError(f"Public contract-status request failed (HTTP {error.code})") from None


def check(github: GitHub, repository: str, sha: str, actor_id: str, *, within: float = 1200) -> None:
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Expected the public repository and its exact SDK commit")
    if not re.fullmatch(r"[1-9][0-9]*", actor_id):
        raise ValueError("Configure SDK_SCHEMA_STATUS_ACTOR_ID with the trusted status publisher's public user ID")
    request_id = uuid.uuid4().hex
    description = f"request {request_id}"
    _ = github.request(
        f"repos/{repository}/statuses/{sha}",
        {
            "state": "pending",
            "context": CONTEXT,
            "description": description,
        },
    )
    print("Requested the SDK contract check. Waiting for its public result.", flush=True)
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        page = 1
        while True:
            try:
                statuses = github.request(f"repos/{repository}/commits/{sha}/statuses?per_page=100&page={page}")
            except (urllib.error.URLError, ConnectionError, TimeoutError) as error:
                # A dropped connection to GitHub says nothing about the check: read again on the next poll.
                print(f"Reading the public result failed ({type(error).__name__}); polling again.", flush=True)
                break
            # GitHub returns history newest first. A later result for a cancelled
            # request must not hide this request's completed result.
            for status in statuses:
                if (
                    status["context"] == CONTEXT
                    and status["creator"] is not None
                    and str(status["creator"]["id"]) == actor_id
                    and (status["description"] or "").startswith(description + ": ")
                ):
                    if status["state"] == "success":
                        print("The installed SDK contract matches its snapshot.")
                        return
                    if status["state"] in {"failure", "error"}:
                        raise RuntimeError(
                            "The installed SDK contract check failed. Its owner must inspect the private diagnostics."
                        )
            if len(statuses) < 100:
                break
            page += 1
        time.sleep(min(10, max(0, deadline - time.monotonic())))
    raise TimeoutError("The SDK contract check did not publish a result before its deadline")


if __name__ == "__main__":
    check(
        GitHub(os.environ["GH_TOKEN"]),
        os.environ["GITHUB_REPOSITORY"],
        os.environ["SDK_SHA"],
        os.environ.get("SDK_SCHEMA_STATUS_ACTOR_ID", ""),
    )
