"""Which names a server may choose for a file the SDK saves.

A name the server chose decides where a download is written only when nothing
would act on a file of that name: no shell, build tool, project loader or file
manager. Such a name is refused rather than renamed, so the caller picks one
(`filename=`). A name the caller passes is never checked.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path, PureWindowsPath

# File names a build tool, package manager, language runtime or file manager reads
# from the directory it runs in, folded (see `_fold`). Hidden files are refused
# separately.
_PROJECT_FILE_NAMES = frozenset(
    {
        # make, just, rake, task and similar runners
        "makefile", "gnumakefile", "bsdmakefile", "justfile", "rakefile", "taskfile.yml",
        "taskfile.yaml", "taskfile.dist.yml", "taskfile.dist.yaml", "magefile.go", "earthfile",
        "tiltfile", "procfile", "vagrantfile", "dockerfile", "containerfile", "compose.yml",
        "compose.yaml", "docker-compose.yml", "docker-compose.yaml",
        # JavaScript
        "package.json", "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml",
        "pnpm-workspace.yaml", "bunfig.toml", "deno.json", "deno.jsonc",
        # Python
        "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "pipfile", "tox.ini",
        "pytest.ini", "noxfile.py",
        # npm runs node-gyp on a package's binding.gyp at install
        "binding.gyp",
        # Ruby, PHP
        "gemfile", "gemfile.lock", "composer.json",
        # Go, Rust
        "go.mod", "go.sum", "go.work", "cargo.toml", "build.rs",
        # JVM
        "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts", "gradlew",
        "gradlew.bat", "gradle.properties", "pom.xml", "mvnw", "mvnw.cmd", "build.sbt", "build.xml",
        # C, C++, Bazel, Nix, Swift
        "cmakelists.txt", "meson.build", "configure", "build", "build.bazel", "workspace",
        "workspace.bazel", "module.bazel", "flake.nix", "shell.nix", "default.nix", "devbox.json",
        "package.swift",
        # Environment managers
        "mise.toml", "rust-toolchain", "rust-toolchain.toml",
        # Windows Explorer reads these when it opens the folder
        "desktop.ini", "autorun.inf", "thumbs.db",
    }
)  # fmt: skip

# Extensions of files a program runs or loads from the working directory by their
# name alone, or that a file manager acts on when the folder is opened, folded.
_ACTED_ON_EXTENSIONS = frozenset(
    {
        # cmd.exe runs a program from the working directory before PATH, for every
        # extension in the default PATHEXT; PowerShell scripts and DLLs next to it.
        ".com", ".exe", ".bat", ".cmd", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msc",
        ".ps1", ".psm1", ".psd1", ".dll", ".scr", ".pif", ".cpl", ".hta", ".msi", ".jar",
        # Explorer, Finder and Linux desktops act on these when the folder is shown or
        # the file is opened.
        ".lnk", ".url", ".scf", ".library-ms", ".searchconnector-ms", ".desktop", ".command",
        ".terminal",
        # Python imports source and native modules from the working directory under
        # python -m and -c, shadowing the module of the same name (json.py, json.so,
        # conftest.py, sitecustomize.py).
        ".py", ".pyc", ".pth", ".so", ".pyd",
        # Node's require loads index.node from a directory as native code.
        ".node",
    }
)  # fmt: skip

# Names Windows maps to a device whatever their extension, folded.
_WINDOWS_DEVICE_NAMES = frozenset({"con", "prn", "aux", "nul", "conin$", "conout$", "clock$"})

_WINDOWS_SPECIAL = set('<>:"|?*\\/')


def _fold(name: str) -> str:
    """The form a lookup that ignores case and Unicode width compares: macOS and Windows
    file systems ignore case with Unicode folding, so a Kelvin sign K matches k."""
    return unicodedata.normalize("NFKC", name).casefold()


def _is_windows_port(stem: str) -> bool:
    """COM0-9 and LPT0-9 (NFKC has already turned superscript digits into digits)."""
    return stem[:3] in {"com", "lpt"} and len(stem) == 4 and stem[3] in "0123456789"


def refused_name_reason(name: str) -> str | None:
    """Why `name`, a single path element the server chose, must not be used, or None."""
    if name.strip() == "" or name in {".", ".."}:
        return "nothing usable is left"
    # Each check reads the name as sent and as folded, so a fullwidth dot, slash
    # or asterisk counts as the character it folds to.
    folded = _fold(name)
    for char in name + folded:
        category = unicodedata.category(char)
        if category in {"Cc", "Cf", "Cs"}:
            return "it holds a control or invisible character"
        if char in _WINDOWS_SPECIAL:
            return "it holds a character Windows gives a meaning"
    if name.endswith((".", " ")) or folded.endswith((".", " ")):
        return "it ends with a dot or a space, which Windows removes"
    if name.startswith(".") or folded.startswith("."):
        return "it is a hidden file, which shells and tools read as configuration"
    if name.startswith("-") or folded.startswith("-"):
        return "it starts with a dash, which a command given * reads as an option"
    if folded in _PROJECT_FILE_NAMES:
        return "build tools and project loaders read a file of that name"
    dot = folded.rfind(".")
    if dot > 0 and folded[dot:] in _ACTED_ON_EXTENSIONS:
        return "programs run or load a file with that extension from the folder"
    stem = folded.split(".", 1)[0].rstrip(" ")
    if stem in _WINDOWS_DEVICE_NAMES or _is_windows_port(stem):
        return "Windows reserves it for a device"
    return None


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
