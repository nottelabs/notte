"""Which names a server or a page may choose for a file written to disk.

A name someone else chose decides where a file is written only when nothing would
act on a file of that name: no shell, build tool, project loader, coding agent or
file manager. Rather than list every name such a program reads, which grows with
each tool, a name is kept only when its extension is one of a short list of
document, data, media and archive formats that programs open only when a person
asks them to. A name without an extension (Makefile, Brewfile, configure) is
refused, and so is any other extension (.ts, .mjs, .go, .sh, .yml, .tf, .cfg).
The few names with such an extension that a tool still reads on its own
(package.json, CLAUDE.md, main.tf.json, jest.config.json) are refused by name.

The SDK refuses such a name, so the caller picks one; the browser saves the file
under `inert_file_name` instead. The same rules are in the Node SDK
(`node-sdk/src/file-names.ts`) and notte-cli (`internal/cmd/download_name.go`).
"""

from __future__ import annotations

import unicodedata

# Extensions of files that programs open only when a person asks them to, folded and
# with their dot. Anything else, or no extension, is refused.
INERT_EXTENSIONS = frozenset(
    {
        # Documents and text
        ".pdf", ".txt", ".md", ".rtf", ".csv", ".tsv", ".doc", ".docx", ".xls", ".xlsx", ".ppt",
        ".pptx", ".odt", ".ods", ".odp", ".epub", ".ics", ".vcf", ".eml",
        # Data and logs
        ".json", ".jsonl", ".ndjson", ".geojson", ".xml", ".parquet", ".har", ".log", ".bin", ".dat",
        # Web pages, opened in a browser
        ".html", ".htm", ".mhtml", ".svg",
        # Images
        ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".tif", ".tiff", ".heic", ".avif",
        # Audio and video
        ".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".mp4", ".mov", ".webm", ".mkv", ".avi",
        # Archives, which act on nothing until a person extracts them
        ".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".zst",
        # What `inert_file_name` appends to a refused name
        ".download",
    }
)  # fmt: skip

# Names with an inert extension that a tool still reads from the directory it runs in,
# folded: it runs commands or loads code the file names, or a coding agent takes the
# file as its instructions.
PROJECT_FILE_NAMES = frozenset(
    {
        # Package managers and task runners
        "package.json", "package-lock.json", "npm-shrinkwrap.json", "deno.json", "composer.json",
        "devbox.json", "requirements.txt",
        # Configuration that runs commands (build, deploy, watch, git hooks) or loads code
        "nodemon.json", "vercel.json", "now.json", "firebase.json", "cdk.json", "nx.json",
        "project.json", "workspace.json", "angular.json", "lerna.json", "wrangler.json",
        "lefthook.json", "lefthook-local.json", "tslint.json", "tsconfig.json", "jsconfig.json",
        "app.json", "serverless.json", "host.json", "local.settings.json", "dprint.json",
        "vcpkg.json", "vcpkg-configuration.json", "conanfile.txt",
        # MCP servers are commands a coding agent starts
        "mcp.json", "opencode.json", "crush.json",
        # Build files
        "cmakelists.txt", "pom.xml", "build.xml", "phpunit.xml",
        # Coding agents read these as their instructions
        "agents.md", "agent.md", "claude.md", "claude.local.md", "gemini.md", "qwen.md", "crush.md",
        "warp.md",
    }
)  # fmt: skip

# Endings of names a tool loads, whatever comes before them, folded: Terraform reads
# every *.tf.json as configuration and *.auto.tfvars.json and terraform.tfvars.json
# as variables.
_PROJECT_FILE_SUFFIXES = (".tf.json", ".tfvars.json")

# Names Windows maps to a device whatever their extension, folded.
_WINDOWS_DEVICE_NAMES = frozenset({"con", "prn", "aux", "nul", "conin$", "conout$", "clock$"})

_WINDOWS_SPECIAL = set('<>:"|?*\\/')

QUARANTINE_SUFFIX = ".download"
# Most file systems limit a name to 255 bytes.
_MAX_NAME_BYTES = 255


def _fold(name: str) -> str:
    """The form a lookup that ignores case and Unicode width compares: macOS and Windows
    file systems ignore case with Unicode folding, so a Kelvin sign K matches k."""
    return unicodedata.normalize("NFKC", name).casefold()


def _extension(name: str) -> str | None:
    dot = name.rfind(".")
    return name[dot:] if dot > 0 else None


def _is_windows_port(stem: str) -> bool:
    """COM0-9 and LPT0-9 (NFKC has already turned superscript digits into digits)."""
    return stem[:3] in {"com", "lpt"} and len(stem) == 4 and stem[3] in "0123456789"


def refused_name_reason(name: str) -> str | None:
    """Why `name`, a single path element someone else chose, must not be used, or None."""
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
    if folded in PROJECT_FILE_NAMES or folded.endswith(_PROJECT_FILE_SUFFIXES):
        return "build tools, project loaders or coding agents read a file of that name"
    # The extension as sent must be the one it folds to: "report．pdf" has none.
    extension = _extension(name)
    if extension is None or _fold(extension) not in INERT_EXTENSIONS or _extension(folded) != _fold(extension):
        return (
            "it has no extension or one that programs may run or load; only document, data, "
            + "media and archive extensions are kept"
        )
    # x.config.json: Jest, Babel, Capacitor and others read <tool>.config.<ext>.
    # A quarantined name such as nuget.config.download is read by none of them.
    parts = folded.split(".")
    if len(parts) >= 3 and parts[-2] == "config" and parts[-1] != QUARANTINE_SUFFIX[1:]:
        return "build tools and project loaders read a file of that name"
    stem = parts[0].rstrip(" ")
    if stem in _WINDOWS_DEVICE_NAMES or _is_windows_port(stem):
        return "Windows reserves it for a device"
    return None


def _fit(name: str, room: int) -> str:
    """`name` cut to `room` bytes of UTF-8, on a character boundary."""
    return name.encode()[:room].decode(errors="ignore")


def _usable_char(char: str) -> bool:
    """False for a character `refused_name_reason` refuses wherever it is, as sent or folded."""
    return all(
        unicodedata.category(c) not in {"Cc", "Cf", "Cs"} and c not in _WINDOWS_SPECIAL for c in char + _fold(char)
    )


def inert_file_name(name: str) -> str:
    """`name` when `refused_name_reason` accepts it, else a name derived from it that it accepts.

    A refused name, or one longer than 255 bytes, keeps what it was, with characters that are refused anywhere
    replaced by `_` and without leading dots and dashes, and gets
    `QUARANTINE_SUFFIX`: a page's Makefile is saved as Makefile.download and its
    .zshrc as zshrc.download, which nothing reads, while a person can still see
    what the page sent. `name` is a single path element.
    """
    # A name over the file system's limit cannot be created; it is cut below.
    if refused_name_reason(name) is None and len(name.encode()) <= _MAX_NAME_BYTES:
        return name
    room = _MAX_NAME_BYTES - len(QUARANTINE_SUFFIX.encode())
    kept = "".join(char if _usable_char(char) else "_" for char in name)
    kept = kept.lstrip(".-\uff0e\uff0d ").rstrip(".\uff0e ")
    for candidate in (kept, f"download-{kept}") if kept else ():
        quarantined = _fit(candidate, room) + QUARANTINE_SUFFIX
        if refused_name_reason(quarantined) is None:
            return quarantined
    return "download" + QUARANTINE_SUFFIX
