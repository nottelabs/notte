"""Combine exported public SDK methods and types into the site reference."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1])
OUT = ROOT / "content" / "docs" / "reference"

PY = "sdk-reference"
TS = "typescript-sdk-reference"
PAGES: dict[str, tuple[str, str, list[str], list[str]]] = {
    "python": (
        "Python SDK",
        "Install the Python SDK, create a client, authenticate, and handle rate limits and errors.",
        [f"{PY}/notteclient/__init__", f"{PY}/authentication", f"{PY}/rate-limits", f"{PY}/errors"],
        [f"{PY}/notteclient"],
    ),
    "python/session": (
        "Sessions",
        "Create a remote browser session and every method on it: execute, observe, scrape, cookies, replay and more.",
        [f"{PY}/manual/session"],
        [f"{PY}/remotesession"],
    ),
    "python/types": ("Types", "Fields and return values for Python SDK methods.", [], [f"{PY}/misc"]),
    "python/actions": (
        "Actions",
        "Every action type that session.execute() accepts, with its fields.",
        [],
        [f"{PY}/misc"],
    ),
    "python/function": (
        "Function",
        "Deploy, run, update, fork and delete functions from Python.",
        [f"{PY}/manual/function"],
        [f"{PY}/nottefunction"],
    ),
    "python/vault": (
        "Vault",
        "Create vaults and add, list and delete credentials from Python.",
        [f"{PY}/manual/vault"],
        [f"{PY}/nottevault"],
    ),
    "python/persona": (
        "Persona",
        "Create personas, phone numbers and credentials, and read their emails and SMS from Python.",
        [f"{PY}/manual/persona"],
        [f"{PY}/nottepersona"],
    ),
    "python/file-storage": (
        "File storage",
        "Upload files to sessions and download the files they produce.",
        [f"{PY}/manual/file_storage"],
        [f"{PY}/remotefilestorage"],
    ),
    "python/async": ("Async client", "Use the SDK with asyncio.", [f"{PY}/manual/async"], []),
    "typescript": (
        "TypeScript SDK",
        "Install the TypeScript SDK, create a client, authenticate, and handle rate limits and errors.",
        [f"{TS}/authentication", f"{TS}/rate-limits", f"{TS}/errors"],
        [f"{TS}/client"],
    ),
    "typescript/session": (
        "Sessions",
        "Create a remote browser session and every method on it.",
        [f"{TS}/manual/session"],
        [f"{TS}/session"],
    ),
    "typescript/function": (
        "Function",
        "Deploy, run, schedule and manage functions from TypeScript.",
        [f"{TS}/manual/function"],
        [f"{TS}/function"],
    ),
    "typescript/vault": (
        "Vault",
        "Create vaults and manage credentials from TypeScript.",
        [f"{TS}/manual/vault"],
        [f"{TS}/vault"],
    ),
    "typescript/persona": (
        "Persona",
        "Create personas and read their messages from TypeScript.",
        [f"{TS}/manual/persona"],
        [f"{TS}/persona"],
    ),
    "typescript/file-storage": (
        "File storage",
        "Upload and download session files from TypeScript.",
        [f"{TS}/manual/remotefilestorage"],
        [f"{TS}/remotefilestorage"],
    ),
    "typescript/secrets": (
        "Secrets",
        "Manage secrets from TypeScript.",
        [f"{TS}/manual/nottesecrets"],
        [f"{TS}/nottesecrets"],
    ),
    "typescript/managed-auth": (
        "Managed auth",
        "Create connect links and manage connections from TypeScript.",
        [f"{TS}/manual/nottemanagedauth"],
        [f"{TS}/nottemanagedauth"],
    ),
    "typescript/anything": (
        "Anything",
        "Run the Anything API from TypeScript.",
        [f"{TS}/manual/notteanything"],
        [f"{TS}/notteanything"],
    ),
    "typescript/usage": ("Usage", "Read usage from TypeScript.", [f"{TS}/manual/notteusage"], [f"{TS}/notteusage"]),
    "typescript/resources": (
        "Resources",
        "Low-level resource clients: sessions, profiles, vaults, personas, functions and files.",
        [],
        [f"{TS}/resources"],
    ),
    "typescript/files": (
        "Session files",
        "Read files in a session with the Files client.",
        [f"{TS}/manual/files"],
        [f"{TS}/files"],
    ),
    "typescript/encryption": (
        "Encryption",
        "Use the SDK encryption helpers.",
        [f"{TS}/manual/encryption"],
        [f"{TS}/encryption"],
    ),
    "typescript/pagefetchresponse": (
        "Fetch responses",
        "Read the status, headers and body of a fetch response.",
        [f"{TS}/manual/pagefetchresponse"],
        [f"{TS}/pagefetchresponse"],
    ),
    "typescript/notteapierror": (
        "API errors",
        "Inspect errors returned by the Notte API.",
        [f"{TS}/manual/notteapierror"],
        [f"{TS}/notteapierror"],
    ),
    "typescript/actionexecutionerror": (
        "Action errors",
        "Inspect browser action failures.",
        [f"{TS}/manual/actionexecutionerror"],
        [f"{TS}/actionexecutionerror"],
    ),
    "typescript/types": ("Types", "Action and output types used by the TypeScript SDK.", [], [f"{TS}/types"]),
}

# original docs path -> new site path, for rewriting links
LINKS = {
    "api-reference/rate-limits": "reference/rate-limits",
    "mcp-server": "mcp",
    "cli-reference/index": "cli",
    "features/sessions/observe-migration": "control/observe-migration",
    "typescript-sdk-reference/manual/notteapierror": "reference/typescript#error-handling",
    "typescript-sdk-reference/manual/nottetimeouterror": "reference/typescript#error-handling",
    "typescript-sdk-reference/manual/client": "reference/typescript",
    "typescript-sdk-reference/client": "reference/typescript",
    "sdk-reference/remotesession": "reference/python/session",
    "sdk-reference/misc": "reference/python/actions",
    "sdk-reference/nottefunction": "reference/python/function",
    "sdk-reference/nottevault": "reference/python/vault",
    "sdk-reference/nottepersona": "reference/python/persona",
    "sdk-reference/remotefilestorage": "reference/python/file-storage",
    "sdk-reference/notteclient": "reference/python",
    "sdk-reference/manual/index": "reference/python",
    "sdk-reference/manual/session": "reference/python/session",
    "sdk-reference/manual/function": "reference/python/function",
    "sdk-reference/manual/vault": "reference/python/vault",
    "sdk-reference/manual/persona": "reference/python/persona",
    "sdk-reference/manual/file_storage": "reference/python/file-storage",
    "sdk-reference/manual/async": "reference/python/async",
    "concepts/sessions": "sessions",
    "concepts/vaults": "logins/vaults",
    "concepts/personas": "logins/personas",
    "concepts/functions": "functions",
    "concepts/file-storage": "sessions/files",
    "concepts/scraping": "data/fetch",
    "concepts/search": "data/search",
    "concepts/access-tokens": "get-started/access-tokens",
    "features/sessions/browser-profiles": "logins/profiles",
    "features/sessions/act": "control/ai-actions",
    "features/sessions/playwright": "control/cdp",
    "features/sessions/cookies": "sessions/cookies",
    "features/sessions/configuration": "sessions/configuration",
    "features/sessions/lifecycle": "sessions/lifecycle",
    "features/sessions/proxies": "stealth/proxies",
    "features/sessions/recordings": "observability/recordings",
    "features/sessions/live-view": "observability/live-view",
    "features/sessions/stealth-mode": "stealth",
    "features/sessions/captcha-solving": "stealth/captcha-solving",
    "quickstart": "get-started/code",
    "features/functions/creating": "functions/deploy",
    "features/functions/invocations": "functions/run",
    "features/functions/schedules": "functions/schedules",
    "features/functions/errors": "functions/errors",
    "features/functions/management": "functions/manage",
    "guides/managed-auth": "logins/managed-auth",
}


for dest, (_, _, _, directories) in PAGES.items():
    for directory in directories:
        if dest.startswith("typescript/"):
            LINKS[directory] = "reference/" + dest

PYTHON_TYPES = [
    "actresult",
    "acttimings",
    "choice",
    "cookiedict",
    "createfunctionrunresponse",
    "createphonenumberresponse",
    "deletephonenumberresponse",
    "emailresponse",
    "executionresult",
    "fallbackfillaction",
    "functionrunresponse",
    "multifactorfillaction",
    "observation",
    "replayresponse",
    "response",
    "sessiondebugresponse",
    "sessionfile",
    "sessionresponse",
    "setcookiesresponse",
    "smsresponse",
    "structureddata",
]


def map_link(url: str) -> str:
    m = re.match(r"https://docs\.notte\.cc/([^#)]*?)(?:\.md)?(#[^)]*)?$", url)
    if not m:
        return url
    p, anchor = m.group(1).rstrip("/"), m.group(2) or ""
    for k in sorted(LINKS, key=len, reverse=True):
        if p == k or p.startswith(k + "/"):
            name = p.split("/")[-1]
            if k == "typescript-sdk-reference/resources" and p != k:
                return "/docs/reference/typescript/resources#client" + name.lower()
            if k == "sdk-reference/misc" and name in PYTHON_TYPES:
                return f"/docs/reference/python/types#{name}"
            if p == "sdk-reference/misc/nottefunction":
                return "/docs/reference/python/function"
            if k == "sdk-reference/notteclient" and name.strip("_") == "init":
                return "/docs/reference/python#client-configuration"
            base = f"/docs/{LINKS[k]}"
            if "#" in base:
                return base
            if name == "__init__":
                return base + "#parameters"
            return base + (anchor or ("" if p == k else "#" + name.lower()))
    return url


def strip_boiler(t: str) -> str:
    t = re.sub(r"\A(> .*\n)+\n?", "", t)  # documentation index quote
    t = re.sub(r"> \[!TIP\]\n>\n> Read \[the Notte skill\].*\n\n?", "", t)
    t = re.sub(r"\n*This documentation is built and hosted on \[Mintlify\].*\n?$", "\n", t)
    t = t.replace(" theme={null}", "")
    t = re.sub(r"\[Source: [^\]]+\]\([^)]+\)\n\n?", "", t)
    return t


def fences(t: str) -> str:
    # ```python file.py  ->  ```python file=file.py
    def fix(m: re.Match[str]) -> str:
        lang, rest = m.group(1), m.group(2).strip()
        meta = f" file={rest}" if rest and "=" not in rest else (f" {rest}" if rest else "")
        return f"```{lang}{meta}"

    return re.sub(r"(?m)^```(\w+)[ \t]+([^\n`]*)$", fix, t)


def sdk_language(text: str, lang: str) -> str:
    """Keep SDK examples language-specific, including in the Markdown export."""

    def keep(match: re.Match[str]) -> str:
        source = match[1]
        if source in {"python", "typescript", "ts", "javascript", "js"}:
            if (source == "python") != (lang == "python"):
                return ""
            source = lang
        meta = re.sub(r"[ \t]+tab=\S+", "", match[2])
        return f"```{source}{meta}\n{match[3]}\n```"

    text = re.sub(r"^```(\w+)([^\n]*)\n(.*?)\n```[ \t]*$", keep, text, flags=re.M | re.S)
    text = text.replace("Node.js SDK", "TypeScript SDK").replace("Node SDK", "TypeScript SDK")
    return re.sub(r"\n{3,}", "\n\n", text)


def links(t: str) -> str:
    return re.sub(r"\]\((https://docs\.notte\.cc/[^)]+)\)", lambda m: "](" + map_link(m.group(1)) + ")", t)


def demote(t: str, by: int) -> str:
    out: list[str] = []
    infence = False
    for line in t.split("\n"):
        if line.startswith("```"):
            infence = not infence
        if not infence and re.match(r"^#{1,5} ", line):
            line = "#" * by + line
        out.append(line)
    return "\n".join(out)


def convert(t: str) -> str:
    return links(fences(strip_boiler(t)))


def split_title(t: str):
    m = re.match(r"# (.+)\n+(?:> (.+)\n+)?", t)
    if not m:
        return None, None, t
    return m.group(1).strip(), (m.group(2) or "").strip(), t[m.end() :]


def redirects() -> None:
    # Preserve curated destinations when a page has moved to a different guide.
    content = ROOT / "content"
    legacy: dict[str, str] = json.loads((content / "legacy.json").read_text())
    for family, lang in ((PY, "python"), (TS, "typescript"), ("cli-reference", "cli")):
        for page in (SRC / family).rglob("*.md"):
            source = "/" + page.relative_to(SRC).with_suffix("").as_posix()
            if source in legacy:
                continue
            if lang == "cli":
                dest = "/docs/cli" if page.stem == "index" else "/docs/cli/" + page.stem
            elif page.parent.name == "manual":
                dest = next(
                    ("/docs/reference/" + key for key, (_, _, intros, _) in PAGES.items() if source[1:] in intros),
                    "/docs/reference/" + lang + ("#error-handling" if page.stem.endswith("error") else ""),
                )
            elif page.parent.name == family:
                dest = f"/docs/reference/{lang}#" + ("error-handling" if page.stem == "errors" else page.stem)
            elif page.stem in ("index", "__init__") and source != "/sdk-reference/notteclient/__init__":
                dest = map_link("https://docs.notte.cc/" + family + "/" + page.parent.name)
            else:
                dest = map_link("https://docs.notte.cc" + source)
            if not dest.startswith("/docs/"):
                raise ValueError(f"Unmapped reference: {source}")
            legacy[source] = dest
    _ = (content / "redirects.json").write_text(json.dumps(legacy, indent=2, sort_keys=True) + "\n")


def main():
    redirects()
    mapped = {d for _, _, _, dirs in PAGES.values() for d in dirs}
    for family in (PY, TS):
        for directory in (SRC / family).iterdir():
            if directory.is_dir() and directory.name != "manual" and f"{family}/{directory.name}" not in mapped:
                raise ValueError(f"Missing SDK page mapping: {directory.name}")
    for path, (title, desc, intros, dirs) in PAGES.items():
        body: list[str] = []
        if path in ("python", "typescript"):
            body.append((ROOT / "scripts" / f"{path}-intro.md").read_text().strip())
        if path == "typescript/function":
            body.append((ROOT / "scripts/typescript-function-intro.md").read_text().strip())
        for src in intros:
            f = SRC / f"{src}.md"
            h, sub, rest = split_title(convert(f.read_text()))
            if src == f"{PY}/notteclient/__init__":
                h = "Client configuration"
            if src.endswith(("authentication", "rate-limits", "errors", "__init__")):
                rest = demote(rest, 1)
                body.append(f"## {h}\n\n" + (sub + "\n\n" if sub else "") + rest.strip())
            else:
                body.append((sub + "\n\n" if sub else "") + rest.strip())
        for d in dirs:
            if not (SRC / d).is_dir():
                raise ValueError(f"Missing SDK source: {d}")
            for f in sorted((SRC / d).glob("*.md")):
                if f.stem in ("index", "__init__"):
                    continue
                if d == f"{PY}/misc" and (f.stem in PYTHON_TYPES) != (path == "python/types"):
                    continue
                h, sub, rest = split_title(convert(f.read_text()))
                rest = demote(rest, 1)
                body.append(f"## {h}\n\n" + (sub + "\n\n" if sub else "") + rest.strip())
        if not body:
            raise ValueError(f"Empty reference page: {path}")
        lang = "python" if path.startswith("python") else "typescript"
        related = {"python": "python/session", "typescript": "typescript/session"}.get(path, lang)
        fm = "\n".join(
            [
                "---",
                f"title: {json.dumps(title)}",
                f"description: {json.dumps(desc)}",
                "type: reference",
                "reviewed: 2026-12-08",
                "related:",
                f"  - reference/{related}",
                "  - reference/api",
                "  - get-started/code",
                "---",
                "",
            ]
        )
        text = fm + "\n\n".join(body).strip() + "\n"
        text = re.sub(r"(?m)^[ \t]+$", "", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        dest = OUT / f"{path}.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        _ = dest.write_text(sdk_language(text, lang))
        print(path, len(text) // 1024, "KB")


if __name__ == "__main__":
    main()
