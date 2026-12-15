"""Export the checked-in SDK and CLI references as plain Markdown, offline.

Run python3 docs/export_reference.py OUTPUT with an empty output directory.
This consumes the existing Sphinx, TypeDoc and CLI output without running a
second SDK build, fetching a hosted export, or evaluating MDX expressions.
"""

import argparse
import html
import json
import re
from pathlib import Path
from textwrap import indent
from urllib.parse import urljoin

SOURCE = Path(__file__).resolve().parent / "src"
REFERENCES = ("sdk-reference", "typescript-sdk-reference", "cli-reference")
FENCE = re.compile(r"(^```[^\n]*\n.*?^```[ \t]*$)", re.M | re.S)
ATTR = re.compile(r'(\w+)=(?:\{("(?:\\.|[^"\\])*")\}|"([^"]*)")')


def attributes(text: str) -> dict[str, str]:
    return {name: json.loads(value) if value else html.unescape(plain) for name, value, plain in ATTR.findall(text)}


def code_span(value: str) -> str:
    if value == "":
        return '`""`'
    delimiter = "`" * (1 + max((len(run) for run in re.findall(r"`+", value)), default=0))
    padding = " " if value.startswith("`") or value.endswith("`") else ""
    return f"{delimiter}{padding}{value}{padding}{delimiter}"


def parameter(match: re.Match[str]) -> str:
    raw, description = match.groups()
    attrs = attributes(raw)
    name = attrs.get("path") or attrs["body"]
    details = [f"`{attrs['type']}`"]
    if raw.endswith(" required"):
        details.append("required")
    if "default" in attrs:
        details.append(f"default {code_span(attrs['default'])}")
    desc = indent(description.strip(), "  ").lstrip()
    return f"- **`{name}`** ({', '.join(details)})" + (f": {desc}" if desc else "")


def prose(text: str, url: str) -> str:
    def card(match: re.Match[str]) -> str:
        attrs = attributes(match[1])
        return f"- [{attrs['title']}]({urljoin(url, attrs['href'])}) " + " ".join(match[2].split())

    text = re.sub(r"\{/\*.*?\*/\}", "", text, flags=re.S)
    text = re.sub(r'<Visibility for="agents">.*?</Visibility>', "", text, flags=re.S)
    text = re.sub(r'</?Visibility(?: for="humans")?>', "", text)
    text = re.sub(r"<ParamField (.*?)>\n(.*?)</ParamField>", parameter, text, flags=re.S)
    text = re.sub(r"^[ \t]*<Card\s+(.*?)>(.*?)</Card>", card, text, flags=re.M | re.S)
    text = re.sub(r'<Accordion title="([^"]+)">', r"### \1", text)
    text = re.sub(r"</?(?:CardGroup|CodeGroup|Columns|Info|Note|Accordion)\b[^>]*>", "", text)
    text = re.sub(r"\]\((/[^)]+|\.\.?/[^)]+)\)", lambda m: "](" + urljoin(url, m[1]) + ")", text)
    return re.sub(r"\n{3,}", "\n\n", text)


def markdown(path: Path, source: Path = SOURCE) -> str:
    _, metadata, body = path.read_text(encoding="utf-8").split("---\n", 2)
    fields: dict[str, str] = {}
    for line in metadata.splitlines():
        key, _, value = line.partition(": ")
        if key in ("title", "description"):
            fields[key] = json.loads(value) if value.startswith('"') else value
    url = "https://docs.notte.cc/" + path.relative_to(source).with_suffix("").as_posix()
    blocks: list[str] = []

    def protect(match: re.Match[str]) -> str:
        blocks.append(match[0])
        return f"\x00{len(blocks) - 1}\x00"

    body = FENCE.sub(protect, body)
    imports = re.compile(r"^import (\w+) from '/(snippets/[^']+|partials/agent-md-notice.mdx)';$", re.M)
    for name, filename in imports.findall(body):
        snippet = ""
        if filename.startswith("snippets/"):
            target = (source / filename).resolve()
            if not target.is_relative_to((source / "snippets").resolve()):
                raise ValueError(f"Invalid snippet path in {path}")
            snippet = FENCE.sub(protect, target.read_text(encoding="utf-8").strip())
        body = re.sub(rf"<{name}\s*/>", lambda _: snippet, body)
    body = imports.sub("", body)
    body = prose(body, url)
    body = re.sub(r"(?m)^([ \t]*)\x00(\d+)\x00", lambda m: indent(blocks[int(m[2])], m[1]), body)
    description = f"\n\n> {fields['description']}" if fields.get("description") else ""
    return f"# {fields['title']}{description}\n\n" + body.strip() + "\n"


def export(output: Path, source: Path = SOURCE) -> None:
    if output.exists() and any(output.iterdir()):
        raise ValueError(f"Expected an empty output directory: {output}")
    for reference in REFERENCES:
        pages = sorted((source / reference).rglob("*.mdx"))
        if not pages:
            raise ValueError(f"No pages in {reference}")
        for path in pages:
            dest = output / path.relative_to(source).with_suffix(".md")
            dest.parent.mkdir(parents=True, exist_ok=True)
            _ = dest.write_text(markdown(path, source), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("output", type=Path)
    export(parser.parse_args().output)
