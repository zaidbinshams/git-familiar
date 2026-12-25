"""The core package must work without the web app, so that other tools can use it."""

import ast
from pathlib import Path

CORE = Path(__file__).resolve().parent.parent / "core"

# Only the web layer may use these. pydantic_settings is what reads .env files.
WEB_ONLY = {"app", "scripts", "fastapi", "starlette", "uvicorn", "pydantic_settings"}


def imported_packages(source: str) -> set[str]:
    """The first part of every import, such as `core` for `core.ingest.github`."""
    names = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return {name.partition(".")[0] for name in names}


def test_core_does_not_import_the_web_layer():
    files = list(CORE.rglob("*.py"))
    assert files, "No files found, so this test would check nothing."

    problems = {
        str(file.relative_to(CORE)): found
        for file in files
        if (found := imported_packages(file.read_text()) & WEB_ONLY)
    }

    assert problems == {}


def test_every_way_to_import_is_noticed():
    source = "import app.config\ndef f():\n    from fastapi.responses import Response"

    assert imported_packages(source) == {"app", "fastapi"}
