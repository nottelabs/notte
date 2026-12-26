"""Every loguru call in the packages keeps outside text out of its format string.

Loguru runs `message.format(*args, **kwargs)` when a call passes any argument besides the
message, keyword arguments such as `exc_info=` included. A message built at run time (an
f-string, a concatenation, a variable) then gets formatted a second time, and a `{` in the
text it quotes (a page attribute, a URL, an exception) makes the logger itself raise.

The rule: a message built at run time is passed alone, and outside text goes in an argument of a
constant template (`logger.error("... {}", text)`). Loguru has no `exc_info` parameter.
"""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [*sorted((ROOT / "packages").glob("*/src")), ROOT / "src"]
LEVELS = {"trace", "debug", "info", "success", "warning", "error", "critical", "exception", "log"}
LOGGER_MODULES = {"loguru", "notte_core.logging"}


def _loguru_names(tree: ast.Module) -> set[str]:
    """Names a module binds to a loguru logger.

    Imports (`from loguru import logger`, notte's wrapper and `get_logger`, `import loguru`), and
    names assigned from one of them (`log = get_logger()`, `log = logger.bind(...)`).
    """
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in LOGGER_MODULES:
            names.update(alias.asname or alias.name for alias in node.names if alias.name in {"logger", "get_logger"})
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in LOGGER_MODULES:
                    names.add(alias.asname or alias.name.split(".")[0])
    assignments = [
        (node.targets if isinstance(node, ast.Assign) else [node.target], node.value)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None
    ]
    changed = True
    while changed:
        changed = False
        for targets, value in assignments:
            if not isinstance(value, (ast.Call, ast.Attribute)) or _root_name(value) not in names:
                continue
            for target in targets:
                if isinstance(target, ast.Name) and target.id not in names:
                    names.add(target.id)
                    changed = True
    return names


def _root_name(node: ast.expr) -> str | None:
    """`logger` for `logger`, `logger.opt(...)`, `logger.bind(...).opt(...)` and `get_logger()`."""
    while True:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Call):
            node = node.func
        elif isinstance(node, ast.Attribute):
            node = node.value
        else:
            return None


def _violations(path: Path, root: Path = ROOT) -> list[str]:
    tree = ast.parse(path.read_text(), filename=str(path))
    names = _loguru_names(tree)
    if not names:
        return []
    found: list[str] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in LEVELS):
            continue
        if _root_name(node.func.value) not in names:
            continue
        where = f"{path.relative_to(root)}:{node.lineno}"
        if any(keyword.arg == "exc_info" for keyword in node.keywords):
            found.append(f"{where}: loguru has no exc_info parameter, so it is a format argument")
        message_index = 1 if node.func.attr == "log" else 0
        if len(node.args) <= message_index:
            continue
        message = node.args[message_index]
        has_arguments = len(node.args) > message_index + 1 or bool(node.keywords)
        if has_arguments and not (isinstance(message, ast.Constant) and isinstance(message.value, str)):
            found.append(f"{where}: a message built at run time is formatted again when the call has arguments")
    return found


def test_sources_are_found() -> None:
    files = [path for source in SOURCES for path in source.rglob("*.py")]
    assert any(path.name == "errors.py" and "notte_browser" in path.parts for path in files)


def test_no_loguru_call_formats_a_message_built_at_run_time() -> None:
    found = [line for source in SOURCES for path in sorted(source.rglob("*.py")) for line in _violations(path)]
    assert not found, "\n".join(found)


def test_the_check_catches_each_form(tmp_path: Path) -> None:
    sample = tmp_path / "sample.py"
    _ = sample.write_text(
        "from notte_core.logging import logger\n"
        "def f(e, text, verbose):\n"
        "    logger.error(f'failed: {e}', exc_info=verbose)\n"  # 3
        "    logger.opt(exception=True).warning('page ' + text, 1)\n"  # 4
        "    logger.log('INFO', text, extra=1)\n"  # 5
        "    logger.info(f'fine: {text}')\n"
        "    logger.error('fine: {}', text)\n"
        "    logger.opt(exception=verbose).error('fine: {}', e)\n"
    )
    lines = sorted({int(line.split(":")[1]) for line in _violations(sample, root=tmp_path)})
    assert lines == [3, 4, 5]


def test_the_check_follows_module_imports_and_assigned_loggers(tmp_path: Path) -> None:
    sample = tmp_path / "sample.py"
    _ = sample.write_text(
        "import loguru\n"
        "import notte_core.logging as notte_logging\n"
        "from notte_core.logging import get_logger\n"
        "log = get_logger()\n"
        "bound = log.bind(step=1)\n"
        "def f(text):\n"
        "    loguru.logger.error(f'{text}', a=1)\n"  # 7
        "    notte_logging.logger.info(text, 1)\n"  # 8
        "    log.error(f'{text}', a=1)\n"  # 9
        "    bound.warning(text, exc_info=True)\n"  # 10
        "    log.info(f'fine: {text}')\n"
        "    print('{}'.format(text), 1)\n"
    )
    lines = sorted({int(line.split(":")[1]) for line in _violations(sample, root=tmp_path)})
    assert lines == [7, 8, 9, 10]
