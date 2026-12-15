"""Exercise the offline export on real generated references and an imported snippet."""

import re
from pathlib import Path

from docs.export_reference import REFERENCES, SOURCE, export, markdown


def test_reference_export(tmp_path: Path) -> None:
    export(tmp_path)
    for family in REFERENCES:
        for source in (SOURCE / family).rglob("*.mdx"):
            result = (tmp_path / source.relative_to(SOURCE).with_suffix(".md")).read_text(encoding="utf-8")
            assert "\x00" not in result, source
            assert result.startswith("# "), source
            assert not re.search(r"</?(?:AgentMdNotice|ParamField|Visibility|CardGroup|CodeGroup)\b", result), source
            assert result.count("```") >= source.read_text(encoding="utf-8").count("```"), source


def test_export_keeps_code_and_converts_only_prose(tmp_path: Path) -> None:
    snippets = tmp_path / "snippets"
    snippets.mkdir()
    code = '```typescript\nconst text = "<Note>literal</Note>";\n```'
    _ = (snippets / "demo.mdx").write_text(f"<CodeGroup>\n{code}\n</CodeGroup>", encoding="utf-8")
    page = tmp_path / "session.mdx"
    _ = page.write_text(
        '---\ntitle: "Session"\n---\n'
        "import Demo from '/snippets/demo.mdx';\n"
        '<ParamField body="mode" type={"string | undefined"} required>\n'
        "Options:\n\n<Demo/>\n</ParamField>\n"
        '<Visibility for="humans">[Read](./read)</Visibility><Visibility for="agents">duplicate</Visibility>',
        encoding="utf-8",
    )
    result = markdown(page, tmp_path)
    assert code.replace("\n", "\n  ") in result
    assert "**`mode`** (`string | undefined`, required)" in result
    assert "[Read](https://docs.notte.cc/read)" in result
    assert "duplicate" not in result


def test_parameter_defaults_belong_to_their_list_items() -> None:
    result = markdown(SOURCE / "typescript-sdk-reference/vault/generatepassword.mdx")
    for name, value in [("length", "20"), ("includeSpecialChars", "true")]:
        item = result.split(f"- **`{name}`**", 1)[1].split("\n- ", 1)[0]
        assert f"Default:\n\n  ```typescript\n  {value}\n  ```" in item


def test_default_keeps_embedded_backticks() -> None:
    result = markdown(SOURCE / "sdk-reference/misc/checkaction.mdx")
    assert "default ``Check a checkbox. Use `True` to check, `False` to uncheck``" in result


def test_empty_string_default_is_visible() -> None:
    result = markdown(SOURCE / "sdk-reference/misc/checkaction.mdx")
    assert '**`id`** (`str`, default `""`)' in result
