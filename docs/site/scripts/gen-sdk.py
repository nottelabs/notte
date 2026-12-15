#!/usr/bin/env python3
"""Generate the Python and TypeScript SDK reference pages from the original docs.notte.cc Markdown export.

Usage: python3 scripts/gen-sdk.py <dir-with-original-md>
Each output page = the class's manual page (intro, constructor) + one `##` section per method/type,
with parameter tables and examples in the target language.
"""

import json
import re
import sys
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1])
OUT = ROOT / "content" / "docs" / "reference"

PY = "sdk-reference"
TS = "typescript-sdk-reference"
PAGES: dict[str, tuple[str, str, list[str], list[str]]] = {
    "python": (
        "Python SDK",
        "Install the Python SDK, create a client, authenticate, and handle rate limits and errors.",
        [f"{PY}/manual/index", f"{PY}/authentication", f"{PY}/rate-limits", f"{PY}/errors"],
        [f"{PY}/notteclient"],
    ),
    "python/session": (
        "Sessions",
        "Create a remote browser session and every method on it: execute, observe, scrape, cookies, replay and more.",
        [f"{PY}/manual/session"],
        [f"{PY}/remotesession"],
    ),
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
        [f"{TS}/manual/client", f"{TS}/authentication", f"{TS}/rate-limits", f"{TS}/errors"],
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


# The Markdown export omits some TypeScript pages. Keep converted source pages
# as fallbacks, preferring an upstream file when it becomes available.
FALLBACK = ROOT / "scripts" / "sdk-fallback"
for dest, (_, _, _, dirs) in PAGES.items():
    for directory in dirs:
        for page in (FALLBACK / directory).glob("*.md"):
            key = f"{directory}/{page.stem}"
            LINKS[key] = f"reference/{dest}#{page.stem}"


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
            if k == "sdk-reference/misc" and name in PYTHON_TYPES:
                return f"/docs/reference/python/types#{name}"
            if p == "sdk-reference/misc/nottefunction":
                return "/docs/reference/python/function"
            if k == "sdk-reference/notteclient" and name.strip("_") == "init":
                return "/docs/reference/python#create-a-client"
            return f"/docs/{LINKS[k]}" + (anchor or ("" if p == k else "#" + name.lower()))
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


def cards(t: str) -> str:
    t = re.sub(r"(?m)^> \[card\] \[([^\]]+)\]\(([^)]+)\)\n>\n> (.+)$", r"- [\1](\2): \3", t)
    t = re.sub(r"(?m)^> \[accordion\] (.+)$", r"**\1**", t)
    return t


PARAM = re.compile(r"^\*\*([\w\\]+)\*\* `([^`]*)`(?: \*required\*)?(?: \(default: ([^)]*)\))?\s*$")


class Parameter(TypedDict):
    name: str
    type: str
    default: str | None
    req: bool
    desc: list[str]


def param_tables(t: str) -> str:
    out: list[str] = []
    lines, i = t.split("\n"), 0
    while i < len(lines):
        if PARAM.match(lines[i]):
            items: list[Parameter] = []
            while i < len(lines) and (
                PARAM.match(lines[i])
                or not lines[i].strip()
                or (
                    items
                    and not lines[i].startswith("#")
                    and not lines[i].startswith("**")
                    and not lines[i].startswith("```")
                    and not lines[i].startswith("|")
                    and not lines[i].startswith("- ")
                )
            ):
                m = PARAM.match(lines[i])
                if m:
                    req = "*required*" in lines[i]
                    items.append(
                        {
                            "name": m.group(1).replace("\\", ""),
                            "type": m.group(2),
                            "default": m.group(3),
                            "req": req,
                            "desc": [],
                        }
                    )
                elif lines[i].strip():
                    items[-1]["desc"].append(lines[i].strip())
                i += 1
            for it in items:
                d = " ".join(it["desc"]).strip()
                bits = [f"`{simplify(it['type'])}`"]
                if it["req"]:
                    bits.append("required")
                if it["default"]:
                    fence = "``" if "`" in it["default"] else "`"
                    bits.append(f"default {fence}{it['default']}{fence}")
                out.append(f"- **`{it['name']}`** ({', '.join(bits)})" + (f": {d}" if d else ""))
            out.append("")
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def simplify(t: str) -> str:
    t = re.sub(r"\b(typing|notte_core\.[\w.]+|notte_sdk\.[\w.]+|pathlib|collections\.abc)\.", "", t)
    t = re.sub(r"Annotated\[(.+?), [^\]]*\]", r"\1", t)
    t = re.sub(r"Literal\[([^\]]+)\]", lambda m: " | ".join(x.strip() for x in m.group(1).split(",")), t)
    return t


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
    return links(param_tables(cards(fences(strip_boiler(t)))))


def split_title(t: str):
    m = re.match(r"# (.+)\n+(?:> (.+)\n+)?", t)
    if not m:
        return None, None, t
    return m.group(1).strip(), (m.group(2) or "").strip(), t[m.end() :]


def main():
    for path, (title, desc, intros, dirs) in PAGES.items():
        body: list[str] = []
        for src in intros:
            f = SRC / f"{src}.md"
            if not f.exists():
                print("missing", src)
                continue
            h, sub, rest = split_title(convert(f.read_text()))
            rest = demote(rest, 1) if src.endswith(("authentication", "rate-limits", "errors")) else rest
            if src.endswith(("authentication", "rate-limits", "errors")):
                body.append(f"## {h}\n\n" + (sub + "\n\n" if sub else "") + rest.strip())
            else:
                body.append((sub + "\n\n" if sub else "") + rest.strip())
        for d in dirs:
            files = {f.name: f for root in (FALLBACK, SRC) for f in (root / d).glob("*.md")}
            for f in sorted(files.values(), key=lambda f: f.name):
                h, sub, rest = split_title(convert(f.read_text()))
                rest = demote(rest, 1)
                body.append(f"## {h}\n\n" + (sub + "\n\n" if sub else "") + rest.strip())
        if not body:
            print("empty", path)
            continue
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
        text = re.sub(r"\n{3,}", "\n\n", text)
        dest = OUT / f"{path}.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        _ = dest.write_text(sdk_language(text, lang))
        print(path, len(text) // 1024, "KB")


if __name__ == "__main__":
    main()
