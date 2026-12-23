"""`get_curl` prints a shell command: every value must stay inside its own argument."""

import json
import os
import stat
import subprocess
from pathlib import Path

import pytest
from notte_sdk import AsyncNotteClient, NotteClient
from notte_sdk.endpoints.base import path_segment
from notte_sdk.endpoints.functions import _curl  # pyright: ignore[reportPrivateUsage]

SERVER = "https://api.notte.cc"

# Each one ends or escapes its argument when pasted into a POSIX shell unquoted, inside '...' or inside "...".
HOSTILE = [
    "'; touch {marker}; echo '",
    '"; touch {marker}; echo "',
    "$(touch {marker})",
    "`touch {marker}`",
    "a\nb'; touch {marker} #",
    "back\\slash' \\'",
    "it's ok",
]
IDS = [f"hostile-{i}" for i in range(len(HOSTILE))]

Variables = dict[str, str | int | list[str | dict[str, str]]]


def _run_in_shell(command: str, tmp_path: Path) -> list[str]:
    """Run `command` in /bin/sh with a fake curl first on PATH and return the arguments curl received."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    args_file = tmp_path / "args"
    fake_curl = bin_dir / "curl"
    _ = fake_curl.write_text(f"#!/bin/sh\nprintf '%s\\0' \"$@\" > '{args_file}'\n")
    fake_curl.chmod(fake_curl.stat().st_mode | stat.S_IXUSR)
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"}
    _ = subprocess.run(["/bin/sh", "-c", command], env=env, cwd=tmp_path, check=True, timeout=10)
    return args_file.read_bytes().decode().split("\0")[:-1]


def _assert_args(args: list[str], url: str, token: str, function_id: str, variables: Variables) -> None:
    assert args[:-1] == [
        "--location",
        url,
        "--header",
        f"x-notte-api-key: {token}",
        "--header",
        "Content-Type: application/json",
        "--header",
        f"Authorization: Bearer {token}",
        "--data",
    ]
    assert json.loads(args[-1]) == {"function_id": function_id, "variables": variables}


@pytest.mark.parametrize("template", HOSTILE, ids=IDS)
def test_get_curl_keeps_every_value_in_its_argument(template: str, tmp_path: Path) -> None:
    marker = tmp_path / "marker"
    value = template.format(marker=marker)
    token = f"key-{value}"
    function_id = f"fn-{value.replace(chr(10), ' ')}"  # an ID cannot hold control characters
    variables: Variables = {"x": value, value: [value, {"nested": value}], "n": 1}
    client = NotteClient(api_key=token, server_url=SERVER)

    command = client.functions.get_curl(function_id, **variables)
    args = _run_in_shell(command, tmp_path)

    assert not marker.exists()
    url = f"{SERVER}/functions/{path_segment(function_id)}/runs/start"
    _assert_args(args, url, token, function_id, variables)
    assert AsyncNotteClient(api_key=token, server_url=SERVER).functions.get_curl(function_id, **variables) == command


@pytest.mark.parametrize("template", HOSTILE, ids=IDS)
def test_curl_quotes_the_url(template: str, tmp_path: Path) -> None:
    marker = tmp_path / "marker"
    url = f"https://example.test/{template.format(marker=marker)}"

    args = _run_in_shell(_curl(url, "key", "fn", {"a": 1}), tmp_path)

    assert not marker.exists()
    _assert_args(args, url, "key", "fn", {"a": 1})
