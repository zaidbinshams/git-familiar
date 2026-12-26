"""Reads package files: what a project is called, and what it depends on.

These files come from strangers, so nothing in them is trusted to be well-formed. A file
that can't be read is left out.
"""

import ast
import json
import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from core.ingest.selection import SourceFile

# Longer lines are no real dependencies or headings, but could take very long to search.
MAX_LINE_LENGTH = 500

DEVELOPMENT = re.compile(r"dev|test|doc|lint|typing|ci\b", re.IGNORECASE)


@dataclass(frozen=True)
class Dependency:
    name: str  # In lower case
    line: int
    is_dev: bool = False


@dataclass
class Package:
    kind: str  # A key of KNOWN, such as "npm"
    path: str
    name: str | None = None
    name_line: int = 1
    dependencies: list[Dependency] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)  # For JSON and TOML files


def read_package(file: SourceFile) -> Package | None:
    """Return None if this isn't a package file, or if it is broken."""
    path = PurePosixPath(file.path.lower())
    read = READERS.get(path.name)
    if path.suffix in (".csproj", ".fsproj"):
        read = _read_dotnet
    elif path.suffix == ".txt" and (
        path.name.startswith("requirements") or path.parent.name == "requirements"
    ):
        read = _read_requirements
    if read is None:
        return None
    try:
        return read(file)
    except (ValueError, SyntaxError, RecursionError, MemoryError):
        return None  # Python reports code that is nested too deeply as a MemoryError


def line_of(text: str, pattern: str, start: int = 0) -> int:
    """The line of the first match after the position `start`, or 1 if there is none."""
    match = re.compile(pattern, re.MULTILINE).search(text, start)
    return text.count("\n", 0, match.start()) + 1 if match else 1


def as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def as_strings(value: Any) -> list[str]:
    items = value if isinstance(value, list) else []
    return [item for item in items if isinstance(item, str)]


def as_name(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


# --- One function per kind of file ---


def _read_npm(file: SourceFile) -> Package:
    data = as_dict(json.loads(file.text))
    package = Package("npm", file.path, as_name(data.get("name")), data=data)
    package.name_line = line_of(file.text, r'"name"\s*:')
    for section in (
        "dependencies", "peerDependencies", "optionalDependencies", "devDependencies",
    ):
        start = max(0, file.text.find(f'"{section}"'))
        for name in as_dict(data.get(section)):
            line = line_of(file.text, re.escape(json.dumps(name)) + r"\s*:", start)
            is_dev = section == "devDependencies"
            package.dependencies.append(Dependency(name.lower(), line, is_dev))
    return package


def _read_pyproject(file: SourceFile) -> Package | None:
    data = tomllib.loads(file.text)
    project = as_dict(data.get("project"))
    poetry = as_dict(as_dict(data.get("tool")).get("poetry"))
    if not project and not poetry and "dependency-groups" not in data:
        return None  # Many repos use this file only for the settings of their tools

    name = as_name(project.get("name")) or as_name(poetry.get("name"))
    package = Package("Python", file.path, name, data=data)
    package.name_line = line_of(file.text, r"^[ \t]*name\s*=")

    def add_list(requirements: Any, is_dev: bool) -> None:
        start = max(0, file.text.find("dependencies"))
        for requirement in as_strings(requirements):
            name = _requirement_name(requirement)
            if name:
                pattern = rf"[\"']{re.escape(name)}(?![\w.-])"
                line = line_of(file.text, pattern, start)
                package.dependencies.append(Dependency(_python_name(name), line, is_dev))

    def add_table(table: Any, is_dev: bool) -> None:
        for name in as_dict(table):
            if name != "python":
                line = line_of(file.text, rf"^[ \t]*[\"']?{re.escape(name)}[\"']?\s*=")
                package.dependencies.append(Dependency(_python_name(name), line, is_dev))

    add_list(project.get("dependencies"), False)
    for extra, requirements in as_dict(project.get("optional-dependencies")).items():
        add_list(requirements, bool(DEVELOPMENT.search(extra)))
    for requirements in as_dict(data.get("dependency-groups")).values():
        add_list(requirements, True)
    add_table(poetry.get("dependencies"), False)
    add_table(poetry.get("dev-dependencies"), True)
    for group in as_dict(poetry.get("group")).values():
        add_table(as_dict(group).get("dependencies"), True)
    return package


def _read_requirements(file: SourceFile) -> Package:
    package = Package("Python", file.path)
    is_dev = bool(DEVELOPMENT.search(PurePosixPath(file.path).stem))
    for number, line in enumerate(file.text.split("\n"), 1):
        name = _requirement_name(line)
        if name:
            package.dependencies.append(Dependency(_python_name(name), number, is_dev))
    return package


def _read_setup_py(file: SourceFile) -> Package | None:
    """Only reads the code. It is never run."""
    for node in ast.walk(ast.parse(file.text)):
        if not isinstance(node, ast.Call):
            continue
        called = getattr(node.func, "id", getattr(node.func, "attr", None))
        if called != "setup":
            continue
        package = Package("Python", file.path, name_line=node.lineno)
        for argument in node.keywords:
            if argument.arg == "name" and isinstance(argument.value, ast.Constant):
                package.name = as_name(argument.value.value)
                package.name_line = argument.value.lineno
            if argument.arg == "install_requires" and isinstance(argument.value, ast.List):
                for item in argument.value.elts:
                    value = item.value if isinstance(item, ast.Constant) else None
                    name = _requirement_name(value) if isinstance(value, str) else None
                    if name:
                        package.dependencies.append(
                            Dependency(_python_name(name), item.lineno)
                        )
        return package
    return None


def _requirement_name(requirement: str) -> str | None:
    """`Flask[async]>=3 ; python_version > "3"` -> `Flask`. Options give None."""
    match = re.match(r"\s*([A-Za-z0-9][\w.-]*)", requirement)
    return match[1] if match else None


def _python_name(name: str) -> str:
    """Python treats these spellings as the same: google_genai, Google-GenAI."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _read_go(file: SourceFile) -> Package:
    package = Package("Go", file.path)
    for number, line in enumerate(file.text.split("\n"), 1):
        module = re.match(r"module\s+(\S+)", line)
        if module:
            package.name, package.name_line = module[1], number
        # Lines with "indirect" are what the dependencies themselves need.
        required = re.match(r"(?:require\s+|\s+)([\w.~/-]+)\s+v\d\S*\s*(?://\s*(.*))?$", line)
        if required and "indirect" not in (required[2] or ""):
            name = re.sub(r"/v\d+$", "", required[1])  # A new major version
            package.dependencies.append(Dependency(name.lower(), number))
    return package


def _read_cargo(file: SourceFile) -> Package:
    data = tomllib.loads(file.text)
    package = Package(
        "Rust", file.path, as_name(as_dict(data.get("package")).get("name")), data=data
    )
    package.name_line = line_of(file.text, r"^[ \t]*name\s*=")
    sections = [
        (as_dict(data.get("workspace")).get("dependencies"), False),
        (data.get("dependencies"), False),
        (data.get("build-dependencies"), True),
        (data.get("dev-dependencies"), True),
    ]
    for section, is_dev in sections:
        for name in as_dict(section):
            pattern = rf"^[ \t]*{re.escape(name)}\s*[.=]|dependencies\.{re.escape(name)}\]"
            line = line_of(file.text, pattern)
            package.dependencies.append(Dependency(name.lower(), line, is_dev))
    return package


def _read_composer(file: SourceFile) -> Package:
    data = as_dict(json.loads(file.text))
    package = Package("PHP", file.path, as_name(data.get("name")), data=data)
    package.name_line = line_of(file.text, r'"name"\s*:')
    for section in ("require", "require-dev"):
        for name in as_dict(data.get(section)):
            if "/" in name:  # The others are PHP itself and its extensions
                line = line_of(file.text, rf'"{re.escape(name)}"\s*:')
                is_dev = section == "require-dev"
                package.dependencies.append(Dependency(name.lower(), line, is_dev))
    return package


def _by_lines(kind: str, pattern: str) -> Callable[[SourceFile], Package]:
    """For files where every dependency has a line of its own."""
    compiled = re.compile(pattern, re.IGNORECASE)

    def read(file: SourceFile) -> Package:
        package = Package(kind, file.path)
        for number, line in enumerate(file.text.split("\n"), 1):
            match = compiled.search(line[:MAX_LINE_LENGTH])
            if match:
                name = next(group for group in match.groups() if group)
                package.dependencies.append(Dependency(name.lower(), number))
        return package

    return read


_read_dotnet = _by_lines(
    ".NET", r'(?:PackageReference\s+Include|Project\s+Sdk)="([^"]+)"'
)
_read_gradle = _by_lines(
    "Java", r"""["'][\w.-]+:([\w.-]+)[:"']|\bid\s*\(?\s*["']([\w.-]+)["']"""
)

READERS: dict[str, Callable[[SourceFile], Package | None]] = {
    "package.json": _read_npm,
    "pyproject.toml": _read_pyproject,
    "setup.py": _read_setup_py,
    "go.mod": _read_go,
    "cargo.toml": _read_cargo,
    "composer.json": _read_composer,
    "gemfile": _by_lines("Ruby", r"""^[ \t]*gem\s*\(?\s*["']([\w-]+)["']"""),
    "pom.xml": _by_lines("Java", r"<artifactId>\s*([\w.-]+)\s*</artifactId>"),
    "build.gradle": _read_gradle,
    "build.gradle.kts": _read_gradle,
    "pubspec.yaml": _by_lines("Dart", r"^  ([a-z]\w*):"),
    "mix.exs": _by_lines("Elixir", r"\{:(\w+),"),
}
