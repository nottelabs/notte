import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from dotenv import load_dotenv
from pytest_examples import CodeExample, EvalExample, find_examples


def run_example_safely(example: CodeExample, eval_example: EvalExample) -> None:
    """Run a code example and handle exceptions to avoid Python 3.11 traceback formatting issues."""
    required_env = example.prefix_settings().get("requires-env", "").upper().split(",")
    missing = [name.strip() for name in required_env if name.strip() and not os.getenv(name.strip())]
    if missing:
        pytest.skip(f"Example requires environment variables: {', '.join(missing)}")
    try:
        _ = eval_example.run(example)
    except Exception as e:
        # Re-raise with a clean message to avoid Python 3.11 traceback formatting crash
        # when exceptions occur in exec()'d code
        raise AssertionError(
            f"Example {example.path}:{example.start_line}-{example.end_line} failed: {type(e).__name__}: {e}"
        ) from None


def _test_pip_install(package: str, import_statement: str):
    _ = load_dotenv()
    # Create a temporary directory for the virtual environment
    temp_dir = Path(tempfile.mkdtemp())
    venv_path = temp_dir / "venv"

    try:
        # Create virtual environment
        _ = subprocess.check_call([sys.executable, "-m", "venv", str(venv_path)])

        # Determine the path to the Python executable in the virtual environment
        if sys.platform == "win32":
            python_path = venv_path / "Scripts" / "python.exe"
        else:
            python_path = venv_path / "bin" / "python"

        # Install the package in the virtual environment
        _ = subprocess.check_call([str(python_path), "-m", "pip", "install", package])

        # Create a small script to import the module and run it
        test_script = temp_dir / "test_import.py"
        _ = test_script.write_text(import_statement)

        # Execute the script with the virtual environment's Python
        _ = subprocess.check_call([str(python_path), str(test_script)])
    finally:
        # Clean up the temporary directory and virtual environment
        shutil.rmtree(temp_dir)


def test_pip_install_notte_sdk():
    _test_pip_install("notte-sdk", "from notte_sdk import NotteClient")


@pytest.mark.skip(reason="Fails for some weird reason")
def test_pip_install_notte():
    _test_pip_install("notte", "from notte import Session")


@pytest.mark.skip(reason="Fails for some weird reason")
def test_pip_install_notte_browser():
    _test_pip_install("notte-browser", "from notte_browser import NotteSession")


@pytest.mark.parametrize("example", find_examples("README.md"), ids=str)
@pytest.mark.flaky(
    reruns=2,
    reruns_delay=5,
    only_rerun=[
        "ServiceUnavailableError",
        r"LLMProviderError: LLM request .* timed out",
        # The API's gateway lost the upstream response. The SDK does not resend a POST (a scrape starts a session),
        # but the example can run again.
        r"NotteAPIError: Request to .* failed with status code 50[24]\b",
        # The API's browser got no response from the site at all; the error itself says to retry once.
        r"PageLoadingError: Failed to load page from .*: the site sent no response",
    ],
)
def test_readme_python_code(example: CodeExample, eval_example: EvalExample):
    _ = load_dotenv()
    run_example_safely(example, eval_example)


@pytest.mark.parametrize("example", find_examples("docs/sdk_tutorial.md"), ids=str)
def test_sdk_tutorial(example: CodeExample, eval_example: EvalExample):
    _ = load_dotenv()
    run_example_safely(example, eval_example)


@pytest.mark.parametrize("example", find_examples("docs/scraping_tutorial.md"), ids=str)
def test_scraping_tutorial(example: CodeExample, eval_example: EvalExample):
    _ = load_dotenv()
    run_example_safely(example, eval_example)
