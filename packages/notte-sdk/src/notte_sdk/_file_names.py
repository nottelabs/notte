"""Which names a server may choose for a file the SDK saves.

A name the server chose decides where a download is written only when nothing
would act on a file of that name (`notte_core.file_names`). Such a name is
refused rather than renamed, so the caller picks one (`filename=`). A name the
caller passes is never checked.
"""

from __future__ import annotations

from pathlib import Path, PureWindowsPath

from notte_core.file_names import refused_name_reason

__all__ = ["base_name", "refused_name_reason", "server_file_name"]


def base_name(name: str, file_id: str) -> str:
    """The last element of `name`, with `/` and `\\` both treated as separators.

    Raises:
        ValueError: when nothing usable is left.
    """
    safe_name = Path(PureWindowsPath(name).name).name
    if safe_name in {"", ".", ".."}:
        raise ValueError(f"Unsafe filename returned for file {file_id}: {name!r}")
    return safe_name


def server_file_name(name: str, file_id: str) -> str:
    """The name to save a file under when the server chose `name`.

    Raises:
        ValueError: when its last element must not be used (`refused_name_reason`).
    """
    safe_name = base_name(name, file_id)
    reason = refused_name_reason(safe_name)
    if reason is not None:
        raise ValueError(
            f"Refusing to save file {file_id} under the name the server returned, {name!r}: {reason}; "
            + "pass filename= to choose one"
        )
    return safe_name
