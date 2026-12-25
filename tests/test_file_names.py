import re
from pathlib import Path

import pytest
from notte_core.file_names import (
    _PROJECT_FILE_SUFFIXES,  # pyright: ignore[reportPrivateUsage]
    _WINDOWS_DEVICE_NAMES,  # pyright: ignore[reportPrivateUsage]
    INERT_EXTENSIONS,
    PROJECT_FILE_NAMES,
    QUARANTINE_SUFFIX,
    inert_file_name,
    refused_name_reason,
)

# Names that a tool loads as code or configuration from the folder it runs in,
# with an extension or without one. The rule keeps only document, data, media
# and archive extensions, so none of these needs to be listed one by one.
LOADED_BY_TOOLS = [
    "eslint.config.mjs", "next.config.mjs", "vite.config.ts", "tailwind.config.cjs",
    "playwright.config.js", "svelte.config.js", "astro.config.mts", "x_test.go", "main.go",
    "run.sh", "x.bash", "x.zsh", "x.fish", "prod.tfvars", "main_override.tf", "main.tf",
    "compose.override.yml", "compose.override.yaml", "docker-compose.override.yml",
    "ansible.cfg", "Brewfile", "Podfile", "Fastfile", "Jenkinsfile", "Makefile", "configure",
    "conftest.py", "x.rb", "x.ps1", "x.lnk", "x.desktop", "x.webloc", "x.inetloc", "x.fileloc",
    "x.ini", "x.toml", "x.props", "x.targets", "nuget.config", "web.config", "x.envrc",
    # A document or data extension, and still read by a tool.
    "package.json", "deno.json", "composer.json", "vercel.json", "firebase.json", "cdk.json",
    "nodemon.json", "tsconfig.json", "requirements.txt", "CMakeLists.txt", "pom.xml",
    "AGENTS.md", "CLAUDE.md", "Claude.md", "GEMINI.md", "opencode.json", "mcp.json",
    "main.tf.json", "x.auto.tfvars.json", "terraform.tfvars.json", "jest.config.json",
    "babel.config.json",
]  # fmt: skip

ORDINARY = [
    "report.pdf", "REPORT.PDF", "export.csv", "data.json", "export.jsonl", "page.html", "notes.md",
    "photo.jpeg", "clip.mp4", "archive.zip", "data.tar.gz", "trace.har", "Makefile.txt",
    "rapport-\u00e9t\u00e9.pdf", "\u5831\u544a.xlsx", "package-notes.json", "agents-guide.md",
]  # fmt: skip


@pytest.mark.parametrize("name", LOADED_BY_TOOLS)
def test_names_tools_load_are_refused(name: str) -> None:
    assert refused_name_reason(name) is not None


@pytest.mark.parametrize("name", LOADED_BY_TOOLS)
def test_case_and_width_variants_are_refused(name: str) -> None:
    upper = name.upper()
    # Fullwidth letters fold to ASCII on macOS and Windows lookups.
    fullwidth = "".join(chr(ord(c) + 0xFEE0) if "a" <= c <= "z" else c for c in name)
    assert refused_name_reason(upper) is not None
    assert refused_name_reason(fullwidth) is not None


@pytest.mark.parametrize("name", ORDINARY)
def test_ordinary_names_are_kept(name: str) -> None:
    assert refused_name_reason(name) is None
    assert inert_file_name(name) == name


@pytest.mark.parametrize(
    "name",
    [
        # Separators that fold to a dot are not an extension.
        "report\uff0epdf", "report\u2024pdf",
        # Invisible characters before the extension.
        "report\u200b.pdf", "vite.config.ts\u200b.pdf", "evil.sh\u202efdp.",
        # Trailing dots and spaces that Windows strips: "run.sh.pdf." stays a pdf, "x.pdf " does not.
        "x.pdf ", "x.pdf.",
    ],
)  # fmt: skip
def test_separator_and_invisible_variants_are_refused(name: str) -> None:
    assert refused_name_reason(name) is not None


@pytest.mark.parametrize(
    ("name", "saved"),
    [
        ("Makefile", "Makefile.download"),
        (".zshrc", "zshrc.download"),
        ("..bashrc", "bashrc.download"),
        ("--checkpoint=1", "checkpoint=1.download"),
        ("vite.config.ts", "vite.config.ts.download"),
        ("package.json", "package.json.download"),
        ("CON", "download-CON.download"),
        ("nul.txt", "download-nul.txt.download"),
        ("a*b<c.sh", "a_b_c.sh.download"),
        ("report\u202egnp.exe", "report_gnp.exe.download"),
        ("x.pdf.", "x.pdf.download"),
        ("...", "download.download"),
        ("\u200b", "_.download"),
        # Configuration a tool reads keeps its name under the suffix.
        ("nuget.config", "nuget.config.download"),
        ("web.config", "web.config.download"),
        ("jest.config.json", "jest.config.json.download"),
    ],
)
def test_inert_file_name_renames_refused_names(name: str, saved: str) -> None:
    assert inert_file_name(name) == saved
    assert refused_name_reason(saved) is None


def test_inert_file_name_cuts_an_accepted_name_over_the_limit() -> None:
    # A file system refuses a name over 255 bytes, so even a pdf is cut to fit.
    long_pdf = "a" * 300 + ".pdf"
    saved = inert_file_name(long_pdf)
    assert len(saved.encode()) <= 255
    assert saved.endswith(QUARANTINE_SUFFIX)
    exact = "a" * 251 + ".pdf"
    assert inert_file_name(exact) == exact


def test_inert_file_name_fits_the_name_limit() -> None:
    saved = inert_file_name("\u00e9" * 200 + ".sh")
    assert len(saved.encode()) <= 255
    assert saved.endswith(QUARANTINE_SUFFIX)
    assert refused_name_reason(saved) is None


def test_quarantine_suffix_is_inert() -> None:
    assert QUARANTINE_SUFFIX in INERT_EXTENSIONS


def _ts_set(source: str, name: str) -> set[str]:
    body = source.split(f"const {name} = ", 1)[1].split(";", 1)[0]
    return set(re.findall(r"'([^']*)'", body))


def test_node_sdk_uses_the_same_lists() -> None:
    # node-sdk/src/file-names.ts holds the same rule for the Node SDK.
    source = (Path(__file__).parents[1] / "node-sdk" / "src" / "file-names.ts").read_text()
    assert _ts_set(source, "INERT_EXTENSIONS") == set(INERT_EXTENSIONS)
    assert _ts_set(source, "PROJECT_FILE_NAMES") == set(PROJECT_FILE_NAMES)
    assert _ts_set(source, "PROJECT_FILE_SUFFIXES") == set(_PROJECT_FILE_SUFFIXES)
    assert _ts_set(source, "WINDOWS_DEVICE_NAMES") == set(_WINDOWS_DEVICE_NAMES)


def test_sharp_s_folds_to_ss() -> None:
    # Python's casefold maps ß to ss; node-sdk/test/files.test.ts checks the same name.
    assert refused_name_reason("serverle\u00df.json") is not None
