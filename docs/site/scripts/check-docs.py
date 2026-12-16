"""Check the production build against the navigation and original page map."""

import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

root = Path(__file__).resolve().parents[1]
build = Path(sys.argv[1]) if len(sys.argv) > 1 else root / ".next"
app = build / "server/app"
pages = {"/" + str(file.relative_to(app).with_suffix("")): file.read_text() for file in app.glob("docs*/**/*.html")}
pages["/docs"] = (app / "docs.html").read_text()
ids = {url: set(re.findall(r' id="([^"]+)"', body)) for url, body in pages.items()}
tabs = json.loads((root / "content/nav.json").read_text())["tabs"]
errors: list[str] = []
origin = "http://localhost:3210"
checked: set[tuple[str, str]] = set()


def check(source: str, link: str) -> None:
    url = urlsplit(urljoin(origin + "/" + source.lstrip("/"), html.unescape(link)))
    if url.netloc != "localhost:3210" or not url.path.startswith("/docs"):
        return
    path = url.path.removesuffix(".md")
    if path in ("/docs/sitemap", "/docs/llms-full.txt") or path.startswith("/docs/llms-full/"):
        return
    checked.add((source, link))
    if path not in pages or (url.fragment and unquote(url.fragment) not in ids[path]):
        errors.append(f"{source} -> {link}")


for path, body in pages.items():
    for href in set(re.findall(r' href="([^"]+)"', body)):
        check(path, href)
    for src in re.findall(r'<img [^>]*?src="(/[^"]+)"', body):
        if not src.startswith("/_next/") and not (root / "public" / src[1:]).is_file():
            errors.append(f"{path} -> {src}")

for tab in tabs:
    check(tab["label"], tab["href"])
    for section in tab["sections"]:
        for group in [section, *section.get("groups", [])]:
            for item in group.get("items", []):
                check(tab["label"], "/docs/" + item["path"] if item["path"] else "/docs")

for source, destination in json.loads((root / "content/redirects.json").read_text()).items():
    check(source, destination)

# Existing bookmarks can outlive the links in the current navigation.
for bookmark in (
    "/docs/cli/page#navigate",
    "/docs/cli/functions#functions-linked-to-github",
    "/docs/cli/tunnel#requirements",
    "/docs/reference/typescript/function#deploy-and-run-a-function",
):
    check("bookmark", bookmark)

for error in errors:
    print(error)
print(f"{len(pages)} pages, {len(checked)} links, {len(errors)} failures")
sys.exit(bool(errors))
