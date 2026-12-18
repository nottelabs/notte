#!/usr/bin/env python3
"""Generate content/docs/reference/api/<resource>.md from the repository OpenAPI snapshot.

One page per resource. Each endpoint gets a method pill, its parameters, request
body and response fields, and code tabs (the spec's own Python/TypeScript samples
plus a generated cURL call). A hand-written section in scripts/api-overrides/<resource>.md
whose body contains the same "`METHOD /path`" line replaces the generated one.

Run: python3 scripts/gen-api.py
"""

import json
import re
from pathlib import Path
from typing import Any

Schema = dict[str, Any]

ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT.parents[1] / "openapi" / "openapi.json").read_text())
OUT = ROOT / "content" / "docs" / "reference" / "api"
OVERRIDES = ROOT / "scripts" / "api-overrides"
BASE = "https://api.notte.cc"
SCHEMAS = SPEC.get("components", {}).get("schemas", {})

RESOURCES = {
    "extensions": ("Extensions", "Upload, list and manage browser extensions for sessions."),
    "sessions": (
        "Sessions",
        "Start, list, inspect and stop cloud browser sessions, and work with their cookies, files, network logs and replays.",
    ),
    "page": (
        "Page actions",
        "Run actions in a session's page: execute, observe, scrape, act, choose, check and screenshot.",
    ),
    "agents": ("Agents", "Start, inspect and stop web agents."),
    "profiles": (
        "Profiles",
        "Create, list, update and delete browser profiles that keep a browser's state between sessions.",
    ),
    "vaults": ("Vaults", "Create vaults and manage the credentials and cards that sessions can use."),
    "personas": ("Personas", "Create personas with an email address and phone number, and read their messages."),
    "managed-auth": (
        "Managed auth",
        "Create connect links and manage connections that keep users signed in to third-party sites.",
    ),
    "mailboxes": ("Mailboxes", "Connect mailboxes and read their messages."),
    "secrets": ("Secrets", "Store and manage secrets for functions and sessions."),
    "secret-proxy": ("Secret proxy", "Read the host presets of the secret proxy."),
    "session-sharing": ("Session sharing", "View shared sessions."),
    "launch-presets": ("Launch presets", "Get a recommended session configuration for a site."),
    "functions": ("Functions", "Deploy, version, run, schedule and manage functions."),
    "scrape": ("Scrape", "Scrape a page or raw HTML without managing a session."),
    "search": ("Search", "Search the web."),
    "data": (
        "Data APIs",
        "Structured data endpoints: products, companies, people, maps, news, monitors and more.",
    ),
    "anything": ("Anything", "Start an Anything API run."),
    "payments": ("Payments", "Connect payment methods and manage agent payments."),
    "managed-checkout": ("Managed checkout", "Start and read managed checkout runs."),
    "usage": ("Usage", "Read usage and usage logs."),
    "audit": ("Audit", "Read the audit trail of account and workspace changes."),
    "health": ("Health", "Check that the API is up."),
}
TAG_MAP = {
    "Sessions": "sessions",
    "Data APIs": "data",
    "Managed checkout": "managed-checkout",
    "session sharing": "session-sharing",
}
RELATED = {
    "sessions": ["sessions/lifecycle", "sessions/configuration", "reference/python/session"],
    "page": ["control/ai-actions", "control", "reference/python/actions"],
    "profiles": ["logins/profiles"],
    "vaults": ["logins/vaults", "logins/credentials"],
    "personas": ["logins/personas"],
    "managed-auth": ["logins/managed-auth"],
    "functions": ["functions", "functions/run", "reference/python/function"],
    "scrape": ["data/fetch"],
    "search": ["data/search"],
    "data": ["data"],
    "secret-proxy": ["secret-proxies"],
    "usage": ["resources/control-your-spend"],
}
METHODS = ("get", "post", "put", "patch", "delete")
SKIP_HEADERS = {"x-notte-request-origin", "x-notte-sdk-version"}


def resource_of(path: str, op: Schema) -> str:
    if "/page/" in path:
        return "page"
    tag = (op.get("tags") or ["misc"])[0]
    return TAG_MAP.get(tag, tag)


def deref(s: Schema | bool) -> Schema:
    seen = 0
    while isinstance(s, dict) and "$ref" in s and seen < 20:
        s = SCHEMAS.get(s["$ref"].split("/")[-1], {})
        seen += 1
    return s if isinstance(s, dict) else {}


def unwrap(s: Schema) -> tuple[Schema, bool]:
    """Drop `null` from anyOf and merge allOf; return (schema, nullable)."""
    s = deref(s)
    nullable = False
    if "anyOf" in s or "oneOf" in s:
        opts = [o for o in s.get("anyOf", s.get("oneOf", [])) if deref(o).get("type") != "null"]
        nullable = len(opts) < len(s.get("anyOf", s.get("oneOf", [])))
        if len(opts) == 1:
            inner, _ = unwrap(opts[0])
            merged = {**inner, **{k: v for k, v in s.items() if k not in ("anyOf", "oneOf")}}
            return merged, nullable
    if "allOf" in s and len(s["allOf"]) == 1:
        inner, n2 = unwrap(s["allOf"][0])
        return {**inner, **{k: v for k, v in s.items() if k != "allOf"}}, nullable or n2
    return s, nullable


def type_str(s: Schema) -> str:
    s, _ = unwrap(s)
    if "anyOf" in s or "oneOf" in s:
        parts: list[str] = []
        for o in s.get("anyOf", s.get("oneOf", [])):
            t = type_str(o)
            if t != "null" and t not in parts:
                parts.append(t)
        return " or ".join(parts) or "any"
    t: str | list[str] | None = s.get("type")
    if t == "array":
        return type_str(s.get("items", {})) + "[]"
    if isinstance(t, list):
        return " or ".join(x for x in t if x != "null")
    if not t and "properties" in s:
        return "object"
    if not t and "enum" in s:
        return "string"
    return t or "any"


def clean(text: str) -> str:
    text = re.sub(r"\s+", " ", (text or "").strip())
    # Literal URL placeholders would otherwise be parsed as HTML tags.
    text = re.sub(r"(?<!`)(https?://[^\s`<>]+/<[\w-]+>)(?!`)", r"`\1`", text)
    return text.replace("|", "\\|")


def describe(s: Schema) -> str:
    s, _ = unwrap(s)
    out = clean(s.get("description", ""))
    enum = s.get("enum") or deref(s.get("items", {})).get("enum")
    if enum and len(enum) <= 12:
        out += (" " if out else "") + "One of " + ", ".join(f"`{e}`" for e in enum) + "."
    if "default" in s and s["default"] not in (None, "", [], {}):
        d = s["default"]
        d = json.dumps(d) if not isinstance(d, str) else d
        if len(d) <= 40:
            out += (" " if out else "") + f"Default `{d}`."
    return out


def fields_table(schema: Schema, required_col: bool = True) -> str:
    s, _ = unwrap(schema)
    if s.get("type") == "array":
        s, _ = unwrap(s.get("items", {}))
    props = s.get("properties", {})
    if not props:
        return ""
    req = set(s.get("required", []))
    rows = (
        ["| Name | Type | Required | Description |", "| - | - | - | - |"]
        if required_col
        else ["| Field | Type | Description |", "| - | - | - |"]
    )
    for name, p in props.items():
        if required_col:
            rows.append(f"| `{name}` | {type_str(p)} | {'Yes' if name in req else 'No'} | {describe(p)} |")
        else:
            rows.append(f"| `{name}` | {type_str(p)} | {describe(p)} |")
    return "\n".join(rows)


def example_value(s: Schema, depth: int = 0) -> Any:
    s, _ = unwrap(s)
    if "example" in s:
        return s["example"]
    if "default" in s and s["default"] is not None:
        return s["default"]
    if s.get("enum"):
        return s["enum"][0]
    t = s.get("type")
    if t == "object" or "properties" in s:
        if depth > 1:
            return {}
        return {
            k: example_value(v, depth + 1) for k, v in s.get("properties", {}).items() if k in s.get("required", [])
        }
    if t == "array":
        return []
    return {"string": "...", "integer": 1, "number": 1, "boolean": True}.get(t or "", "...")


def request_parts(path: str, op: Schema) -> tuple[str, dict[str, str], Any, bool]:
    url = BASE + re.sub(r"\{(\w+)\}", lambda m: "$" + m[1].upper(), path)
    headers = {"Authorization": "Bearer $NOTTE_API_KEY"} if op.get("security") else {}
    query: list[str] = []
    for param in op.get("parameters", []):
        if not param.get("required"):
            continue
        name = param["name"]
        if param["in"] == "header":
            headers[name] = "$" + name.upper().replace("-", "_")
        elif param["in"] == "query":
            schema, _ = unwrap(param["schema"])
            value = (schema.get("enum") or ["true" if schema.get("type") == "boolean" else "$" + name.upper()])[0]
            query.append(f"{name}={value}")
    if query:
        url += "?" + "&".join(query)
    content = op.get("requestBody", {}).get("content", {})
    payload = None
    if "application/json" in content:
        payload = example_value(content["application/json"].get("schema", {}))
        if path.endswith("/page/choose"):
            payload = {"question": "What page is this?", "options": ["login", "home"]}
        elif path.endswith("/page/act"):
            payload = {"instruction": "Click the search button"}
        elif path.endswith("/page/check"):
            payload = {"question": "Is the search box visible?"}
    return url, headers, payload, "multipart/form-data" in content


def curl_for(method: str, path: str, op: Schema):
    url, headers, payload, upload = request_parts(path, op)
    lines = [f'curl -X {method.upper()} "{url}"']
    lines.extend(f'-H "{key}: {value}"' for key, value in headers.items())
    if payload is not None:
        lines += ['-H "Content-Type: application/json"', f"-d '{json.dumps(payload)}'"]
    if upload:
        lines.append('-F "file=@./file.txt"')
    return " \\\n  ".join(lines)


def http_samples(method: str, path: str, op: Schema):
    """Use direct HTTP where the spec has no SDK example."""
    url, headers, payload, upload = request_parts(path, op)

    def literal(text: str, ts: bool = False) -> str:
        if "$" not in text:
            return json.dumps(text)
        if ts:
            return "`" + re.sub(r"\$(\w+)", r"${process.env.\1}", text) + "`"
        return 'f"' + re.sub(r"\$(\w+)", r"{os.environ['\1']}", text) + '"'

    py = ["import os", "import requests", "", f"url = {literal(url)}"]
    ts: list[str] = []
    if upload:
        ts += [
            'import { readFile } from "node:fs/promises";',
            "",
            "const form = new FormData();",
            'form.append("file", new Blob([await readFile("./file.txt")]), "file.txt");',
            "",
        ]
    ts += [
        f"const url = {literal(url, True)};",
        "const response = await fetch(url, {",
        f'  method: "{method.upper()}",',
    ]
    args = ["url"]
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if headers:
        py.append("headers = {")
        ts.append("  headers: {")
        for k, v in headers.items():
            py.append(f'    "{k}": {literal(v)},')
            ts.append(f'    "{k}": {literal(v, True)},')
        py.append("}")
        ts.append("  },")
        args.append("headers=headers")
    if payload is not None:
        py.append(f"body = {payload!r}")
        args.append("json=body")
        ts.append(f"  body: JSON.stringify({json.dumps(payload)}),")
    if upload:
        py.append('with open("./file.txt", "rb") as file:')
        args.append('files={"file": file}')
        ts.append("  body: form,")
    stream = any("text/event-stream" in r.get("content", {}) for r in op["responses"].values())
    if stream:
        args.append("stream=True")
    py.append(("    " if upload else "") + f"response = requests.{method}({', '.join(args)})")
    py.append("response.raise_for_status()")
    ts += ["});", "if (!response.ok) throw new Error(await response.text());"]
    if stream:
        py += ["for line in response.iter_lines():", "    print(line.decode())"]
        ts += [
            "const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();",
            "while (true) {",
            "  const { done, value } = await reader.read();",
            "  if (done) break;",
            "  console.log(value);",
            "}",
        ]
    elif "204" in op["responses"]:
        py.append("print(response.status_code)")
        ts.append("console.log(response.status);")
    elif any("application/octet-stream" in r.get("content", {}) for r in op["responses"].values()):
        py.append("data = response.content")
        ts.append("const data = await response.arrayBuffer();")
    else:
        py.append("print(response.text)")
        ts.append("console.log(await response.text());")
    return {"Python": ("python", "\n".join(py)), "TypeScript": ("typescript", "\n".join(ts))}


def response_value(schema: Schema, depth: int = 0) -> Any:
    """Prefer documented examples, then expand a bounded representative schema."""
    s = deref(schema)
    if "example" in s:
        return s["example"]
    if s.get("examples"):
        return s["examples"][0]
    if s.get("pattern") == "^[A-Za-z0-9+/]{43}=$":
        return "A" * 43 + "="
    if isinstance(s.get("type"), list) and "null" in s["type"]:
        return None
    if "const" in s:
        return s["const"]
    if s.get("enum"):
        return s["enum"][0]
    if s.get("default") is not None:
        return s["default"]
    if depth > 6:
        return None
    options = s.get("anyOf") or s.get("oneOf")
    if options:
        if any(deref(o).get("type") == "null" for o in options):
            return None
        return response_value(options[0], depth + 1)
    if s.get("allOf"):
        return response_value(s["allOf"][0], depth + 1)
    kind = s.get("type")
    if kind == "object" or "properties" in s:
        return {
            k: response_value(v, depth + 1)
            for k, v in s.get("properties", {}).items()
            if depth < 3 or k in s.get("required", [])
        }
    if kind == "array":
        return (
            [response_value(s["items"], depth + 1)]
            if s.get("items") and "oneOf" not in s["items"] and depth < 4
            else []
        )
    if kind in ("number", "integer"):
        return max(1, s.get("minimum", 0), s.get("exclusiveMinimum", 0) + 1)
    if kind == "boolean":
        return True
    if kind == "null":
        return None
    return {
        "date-time": "2026-01-01T00:00:00Z",
        "date": "2026-01-01",
        "uuid": "00000000-0000-4000-8000-000000000001",
        "uri": "https://example.com",
    }.get(s.get("format") or "", "<string>")


def response_sample(status: str, response: Schema, path: str, op: Schema) -> tuple[str, str]:
    content = response.get("content", {})
    media = content.get("application/json", {})
    schema = media.get("schema")
    if "application/octet-stream" in content:
        return "text", "application/octet-stream\nBinary file contents"
    if "text/event-stream" in content:
        return "text", "text/event-stream\nServer-sent events"
    if not content:
        return "text", "No response body" if status == "204" else response["description"]
    if not schema and "example" not in media:
        return "text", "application/json\nResponse schema not specified"
    sample = media["example"] if "example" in media else response_value(schema)
    if schema and schema.get("$ref", "").endswith("/HTTPValidationError"):
        body = op.get("requestBody", {}).get("content", {})
        first_media: Schema = next(iter(body.values()), Schema())
        fields: dict[str, Schema] = deref(first_media.get("schema", {})).get("properties", {})
        param: Schema = next(iter(op.get("parameters", [])), Schema())
        location = ["body", next(iter(fields))] if fields else [param.get("in", "body"), param.get("name", "<field>")]
        sample = {"detail": [{"loc": location, "msg": "Invalid input", "type": "value_error"}]}
    elif status == "200" and path.endswith("/page/execute"):
        sample["action"] = {"type": "goto", "url": "https://example.com"}
    elif status == "200" and path.endswith("/page/execute/file"):
        sample["action"] = {"type": "download_file", "id": "B1"}
    elif path == "/sessions/start" and status == "200":
        _ = sample.update(
            session_id="sess_example",
            idle_timeout_minutes=5,
            max_duration_minutes=10,
            timeout_minutes=10,
            status="active",
            steps=[],
            warnings=[],
            browser_type="chromium",
        )
    return "json", json.dumps(sample, indent=2)


def with_examples(section: str, method: str, path: str, op: Schema):
    pattern = r"^```\w+ tab=(\S+).*?\n[\s\S]*?\n```"
    matches = list(re.finditer(pattern, section, re.M))
    blocks = {m[1]: m[0] for m in matches}
    for name, (lang, source) in http_samples(method, path, op).items():
        _ = blocks.setdefault(name, f"```{lang} tab={name}\n{source}\n```")
    panels = [blocks[name] for name in ("cURL", "Python", "TypeScript")]
    panels.append("**Example response**")
    for status, response in sorted(op["responses"].items()):
        lang, value = response_sample(status, response, path, op)
        panels.append(f"```{lang} tab={status}\n{value}\n```")
    return section[: matches[0].start()] + "\n\n".join(panels) + section[matches[-1].end() :]


def strip_sample(code: str) -> str:
    return code.strip("\n")


VERBS = {
    "List",
    "Create",
    "Get",
    "Delete",
    "Set",
    "Update",
    "Duplicate",
    "Start",
    "Stop",
    "Read",
    "Run",
    "Connect",
    "Disconnect",
    "Add",
    "Remove",
    "Upload",
    "Download",
    "Pause",
    "Resume",
    "Fork",
    "Check",
    "Search",
    "Execute",
    "View",
    "Recommend",
    "Enable",
    "Disable",
    "Rollback",
    "Refresh",
    "Retrieve",
    "Extract",
    "Invalidate",
    "Cancel",
    "Revoke",
    "Rotate",
    "Restore",
}


def human_title(t: str) -> str:
    words = t.split()
    if len(words) > 1 and words[-1] in VERBS and words[0] not in VERBS:
        words = [words[-1]] + [w.lower() if w[0].isupper() and not w.isupper() else w for w in words[:-1]]
    elif len(words) > 1:
        words = [words[0]] + [w.lower() if w[0].isupper() and not w.isupper() else w for w in words[1:]]
    if words[0] == "List" and len(words) > 1 and not words[-1].endswith("s"):
        words[-1] += "s"
    return " ".join(words)


def endpoint_section(method: str, path: str, op: Schema):
    title = human_title(op.get("summary") or f"{method.upper()} {path}")
    out = [f"## {title}", "", f"`{method.upper()} {path}`", ""]
    if op.get("deprecated"):
        out += ["> [!WARNING]", "> This endpoint is deprecated.", ""]
    desc = re.split(r"\n\s*(Args|Returns|Example|Raises|Parameters):", "\n" + (op.get("description") or ""))[0].strip()
    if desc:
        out += [desc, ""]
    params = [p for p in (deref(x) for x in op.get("parameters", [])) if p.get("name", "").lower() not in SKIP_HEADERS]
    for where, label in (("path", "Path parameters"), ("query", "Query parameters"), ("header", "Headers")):
        ps = [p for p in params if p.get("in") == where]
        if ps:
            out += [f"**{label}**", "", "| Name | Type | Required | Description |", "| - | - | - | - |"]
            for p in ps:
                d = describe(
                    {
                        **deref(p.get("schema", {})),
                        **({"description": p["description"]} if p.get("description") else {}),
                    }
                )
                out.append(
                    f"| `{p['name']}` | {type_str(p.get('schema', {}))} | {'Yes' if p.get('required') else 'No'} | {d} |"
                )
            out.append("")
    content = op.get("requestBody", {}).get("content", {})
    for ctype in ("application/json", "multipart/form-data", "application/x-www-form-urlencoded"):
        if ctype in content:
            t = fields_table(content[ctype].get("schema", {}))
            if t:
                out += ["**Request body**" + ("" if ctype == "application/json" else f" (`{ctype}`)"), "", t, ""]
            break
    for code in ("200", "201", "202"):
        r = op.get("responses", {}).get(code)
        if not r:
            continue
        sch = r.get("content", {}).get("application/json", {}).get("schema")
        if sch:
            resolved, _ = unwrap(sch)
            t = fields_table(sch, required_col=False)
            label = "**Response**" + (" (array of objects)" if resolved.get("type") == "array" else "")
            if t:
                out += [label, "", t, ""]
            else:
                out += [label + f": {type_str(sch)}", ""]
        break
    samples = {s["lang"]: s["source"] for s in op.get("x-codeSamples", [])}
    tabs: list[str] = []
    if "Python" in samples:
        tabs.append(f"```python tab=Python\n{strip_sample(samples['Python'])}\n```")
    if "TypeScript" in samples:
        tabs.append(f"```typescript tab=TypeScript\n{strip_sample(samples['TypeScript'])}\n```")
    tabs.append(
        f"```bash tab=cURL\n{strip_sample(samples['Curl']) if 'Curl' in samples else curl_for(method, path, op)}\n```"
    )
    out += ["\n\n".join(tabs), ""]
    return title, "\n".join(out)


def load_overrides(res: str) -> dict[tuple[str, str], str]:
    f = OVERRIDES / f"{res}.md"
    if not f.exists():
        return {}
    text = f.read_text().split("\n---\n", 1)[-1]
    found: dict[tuple[str, str], str] = {}
    for sec in re.split(r"(?m)^(?=## )", text):
        m = re.search(r"^`(GET|POST|PUT|PATCH|DELETE) (\S+)`$", sec, re.M)
        if m:
            found[(m.group(1).lower(), m.group(2))] = sec.strip() + "\n"
    return found


def slug(t: str):
    t = re.sub(r"[^\w\s-]", "", t.lower()).strip()
    return re.sub(r"\s+", "-", t)


def main():
    by_res: dict[str, list[tuple[str, str, Schema]]] = {r: [] for r in RESOURCES}
    for path, ops in SPEC["paths"].items():
        for method in METHODS:
            if method in ops:
                res = resource_of(path, ops[method])
                by_res.setdefault(res, []).append((method, path, ops[method]))
    OUT.mkdir(parents=True, exist_ok=True)
    for res, eps in by_res.items():
        if res not in RESOURCES:
            raise ValueError(f"Add an API page and navigation for resource {res}")
        title, desc = RESOURCES[res]
        overrides = load_overrides(res)
        sections: list[str] = []
        rows: list[str] = []
        seen: dict[str, int] = {}
        for method, path, op in eps:
            t, sec = endpoint_section(method, path, op)
            if len(t.split()) == 1 or t in seen:
                segs = [x for x in path.split("/") if x and not x.startswith("{")]
                noun = (
                    " ".join(segs[-2:] if len(segs) > 1 and t.lower() == segs[-1] else segs[-1:])
                    .replace("-", " ")
                    .replace("_", " ")
                )
                if t.lower() == noun.split()[-1]:
                    noun = " ".join(segs[-2:-1]).replace("-", " ")
                nt = f"{t} {noun}" if t in VERBS else f"{noun.capitalize()} {t.lower()}"
                sec = sec.replace(f"## {t}\n", f"## {nt}\n", 1)
                t = nt
            seen[t] = 1
            if (method, path) in overrides:
                sec = overrides[(method, path)]
                heading = re.match(r"## (.+)", sec)
                if not heading:
                    raise ValueError(f"Missing heading for {method} {path}")
                t = heading.group(1).strip()
            sections.append(with_examples(sec, method, path, op))
            rows.append(f"| {method.upper()} | `{path}` | [{t}](#{slug(t)}) |")
        if res == "data":
            # Keep the previous section anchor for bookmarks without listing a retired operation.
            sections.append(
                "## YouTube endpoint\n\nSee [YouTube retirement](/docs/data#youtube-retirement) for migration advice."
            )
        related = ["reference/api"] + RELATED.get(res, []) + ["reference/errors"]
        fm = "\n".join(
            [
                "---",
                f"title: {json.dumps(title if title.endswith('APIs') else title + ' API')}",
                f"description: {json.dumps(desc)}",
                "type: reference",
                "reviewed: 2026-12-08",
                "readFirst:",
                "  - reference/api",
                "related:",
                *[f"  - {r}" for r in related[:4]],
                "---",
                "",
            ]
        )
        body = [
            *(["[Anything API documentation](https://anything.notte.cc/docs)", ""] if res == "anything" else []),
            f"{desc} For the base URL, authentication and pagination, see [Conventions and auth](/docs/reference/api). For error codes, see [Errors](/docs/reference/errors).",
            "",
            "## Endpoints",
            "",
            "| Method | Path | Description |",
            "| - | - | - |",
            *rows,
            "",
            *sections,
        ]
        _ = (OUT / f"{res}.md").write_text(fm + "\n".join(body).rstrip() + "\n")
        print(f"{res}: {len(eps)} endpoints, {len(overrides)} overrides")


if __name__ == "__main__":
    main()
