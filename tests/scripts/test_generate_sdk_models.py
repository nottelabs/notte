"""Generation must be complete, reproducible, and fail closed on stale artifacts."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
_spec = importlib.util.spec_from_file_location("generate_sdk_models", ROOT / "scripts/generate_sdk_models.py")
assert _spec is not None and _spec.loader is not None
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)


def test_regeneration_matches_committed_files() -> None:
    # render uses a fresh temporary directory every time: paths/timestamps must not leak.
    assert gen.check_or_write(gen.render(), gen.OUTPUT, check=True)


def test_spec_change_changes_models_and_index(tmp_path: Path) -> None:
    spec = json.loads(gen.SNAPSHOT.read_text())
    spec["components"]["schemas"]["CodegenCoverageProbe"] = {
        "type": "object",
        "required": ["value"],
        "properties": {"value": {"type": "integer", "minimum": 1}},
    }
    snapshot = tmp_path / "changed.json"
    snapshot.write_text(json.dumps(spec))
    generated = gen.render(snapshot)
    assert "class CodegenCoverageProbe(BaseModel)" in generated["models.py"]
    assert '"#/components/schemas/CodegenCoverageProbe": "CodegenCoverageProbe"' in generated["schema_index.json"]
    assert generated["models.py"] != (gen.OUTPUT / "models.py").read_text()


def test_check_detects_missing_and_stale_files_without_writing(tmp_path: Path) -> None:
    expected = {"models.py": "expected\n", "schema_index.json": "{}\n"}
    assert not gen.check_or_write(expected, tmp_path, check=True)
    assert list(tmp_path.iterdir()) == []
    assert gen.check_or_write(expected, tmp_path, check=False)
    (tmp_path / "models.py").write_text("stale\n")
    assert not gen.check_or_write(expected, tmp_path, check=True)
    assert (tmp_path / "models.py").read_text() == "stale\n"


def test_unpinned_generator_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gen, "version", lambda _: "0.0.0")
    with pytest.raises(ValueError, match="datamodel-code-generator==0.86.0 required"):
        gen.render()


def test_generated_models_defer_their_build() -> None:
    from notte_sdk._generated import models
    from pydantic import BaseModel, RootModel

    generated = [
        value
        for value in vars(models).values()
        if isinstance(value, type)
        and issubclass(value, BaseModel)
        and value.__module__ == models.__name__
        # Not pydantic's `RootModel[_RootT]`, the parametrization `_DeferredRootModel` derives from.
        and "[" not in value.__name__
    ]
    assert len(generated) > 400
    assert all(model.model_config.get("defer_build") is True for model in generated)
    roots = [model for model in generated if issubclass(model, RootModel) and model is not models._DeferredRootModel]
    assert roots and all(issubclass(model, models._DeferredRootModel) for model in roots)


def test_a_deferred_model_validates_and_keeps_its_config() -> None:
    from notte_sdk._generated import models
    from pydantic import ValidationError

    # BrandAddress keeps its generated `extra="forbid"` next to `defer_build`.
    assert models.BrandAddress.model_config.get("extra") == "forbid"
    assert models.BrandAddress.model_validate({"street": "1 Main St"}).street == "1 Main St"
    assert models.BrandAddress.__pydantic_complete__
    with pytest.raises(ValidationError):
        _ = models.BrandAddress.model_validate({"unknown": 1})
    assert models.ViewportWidth.model_validate(1280).root == 1280


def test_defer_model_builds_edits_models_only() -> None:
    source = (
        "from typing import Annotated\n\n"
        "from pydantic import BaseModel, ConfigDict, Field, RootModel\n\n\n"
        "class Plain(BaseModel):\n"
        '    """Docs."""\n\n'
        "    value: int\n\n\n"
        "class Configured(BaseModel):\n"
        '    model_config = ConfigDict(\n        extra="forbid",\n    )\n'
        '    name: Annotated[str, Field(title="Name é")] = "é"\n\n\n'
        "class Root(RootModel[list[Plain]]):\n"
        "    root: list[Plain]\n\n\n"
        "class NotAModel:\n"
        "    value = 1\n"
    )
    result = gen.defer_model_builds(source)
    namespace: dict[str, object] = {}
    exec(compile(result, "<generated>", "exec"), namespace)
    plain, configured, root = (namespace[name] for name in ("Plain", "Configured", "Root"))
    assert plain.__doc__ == "Docs."  # type: ignore[union-attr]
    assert plain.model_config == {"defer_build": True}  # type: ignore[union-attr]
    assert configured.model_config == {"defer_build": True, "extra": "forbid"}  # type: ignore[union-attr]
    assert root.__bases__[0].__name__ == "_DeferredRootModel[list[Plain]]"  # type: ignore[union-attr]
    assert root.model_validate([{"value": 1}]).root[0].value == 1  # type: ignore[union-attr]
    assert "NotAModel:\n    value = 1\n" in result
    assert gen.defer_model_builds("x = 1\n") == "x = 1\n"
