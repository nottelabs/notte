"""Build references from local sources only. No submodule or credentials required."""

import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPTS = Path(__file__).resolve().parent
SITE = SCRIPTS.parent
DOCS = SITE / "content/docs"


GROUPS = {
    "page": {
        "Read the page": ["observe", "scrape", "screenshot", "eval-js"],
        "Navigate": [
            "back",
            "forward",
            "goto",
            "reload",
            "new-tab",
            "switch-tab",
            "close-tab",
            "scroll-down",
            "scroll-up",
            "wait",
        ],
        "Interact with elements": ["click", "fill", "form-fill", "check", "select", "press", "upload", "download"],
        "Use the mouse at coordinates": ["mouse-click", "mouse-move", "drag"],
        "Captchas and completion": ["captcha-solve", "complete"],
    },
    "functions": {
        "Functions linked to GitHub": ["git", "pull-request"],
        "Schedules": ["schedules", "schedule", "unschedule"],
        "Secrets": ["secrets"],
    },
}


def group_commands(name: str, text: str) -> str:
    if name not in GROUPS:
        return text
    groups = GROUPS[name]
    commands = {cmd: title for title, names in groups.items() for cmd in names}
    sections: dict[str, list[str]] = {title: [] for title in groups}
    result: list[str] = []
    for section in re.split(r"(?m)^## ", text.strip())[1:]:
        command = section.split("`", 2)[1].split()[2]
        title = commands.get(command)
        if title:
            sections[title].append("### " + section.strip())
        else:
            result.append("## " + section.strip())
    for title, items in sections.items():
        if not items:
            raise ValueError(f"Empty CLI section: {title}")
        header = (SCRIPTS / "schedules.md").read_text().strip() if title == "Schedules" else "## " + title
        result.extend([header, *items])
    return "\n" + "\n\n".join(result) + "\n"


def generate() -> None:
    images = SITE.parent / "src/images"
    output = SITE / "public/images"
    if output.exists():
        shutil.rmtree(output)
    for asset in images.rglob("*"):
        if asset.is_file() and asset.suffix.lower() in {".png", ".jpg", ".gif", ".svg", ".webp"}:
            dest = output / asset.relative_to(images)
            dest.parent.mkdir(parents=True, exist_ok=True)
            _ = shutil.copyfile(asset, dest)
    with TemporaryDirectory() as tmp:
        _ = subprocess.run([sys.executable, SITE.parent / "export_reference.py", tmp], check=True)
        _ = subprocess.run([sys.executable, SCRIPTS / "gen-api.py"], check=True)
        _ = subprocess.run([sys.executable, SCRIPTS / "gen-sdk.py", tmp], check=True)
        (DOCS / "cli").mkdir(exist_ok=True)
        sources = Path(tmp) / "cli-reference"
        intros = SCRIPTS / "cli-intros"
        if {f.name for f in sources.glob("*.md")} != {f.name for f in intros.glob("*.md")}:
            raise ValueError("Update CLI intros and navigation to match the CLI command groups")
        for page in sources.glob("*.md"):
            intro = (intros / page.name).read_text()
            overview = page.name == "index.md"
            marker = "\n## Global flags" if overview else "\n## "
            _, heading, rest = page.read_text().partition(marker)
            if not heading:
                raise ValueError(f"Expected CLI commands or flags in {page.name}")
            dest = DOCS / "cli.md" if overview else DOCS / "cli" / page.name
            _ = dest.write_text(intro + group_commands(page.stem, heading + rest))


if __name__ == "__main__":
    generate()
