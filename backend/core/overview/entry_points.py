"""Finds where programs start, and what others import.

First what the package files say, then what the code itself shows.
"""

import posixpath
import re
from collections.abc import Iterator
from pathlib import PurePosixPath

from core.answers.models import Citation
from core.ingest.selection import SourceFile
from core.overview.models import EntryPoint
from core.overview.packages import Package, as_dict, as_name

PYTHON_SCRIPT = "Python script"

SCRIPT_ENDINGS = ("", ".js", ".mjs", ".cjs", ".ts", ".tsx", "/index.js", "/index.ts")

# Endings of the files, what to look for, and what it means.
IN_CODE: list[tuple[tuple[str, ...], re.Pattern, str]] = [
    (
        (".py",),
        re.compile(
            r"^\w+(?:\s*:[^=\n]+)?\s*=\s*(?:\w+\.)?(FastAPI|Flask|Starlette|Quart|Sanic)\(",
            re.MULTILINE,
        ),
        "Creates the {match} app",
    ),
    (
        (".py",),
        re.compile(r"^if __name__ == [\"']__main__[\"']", re.MULTILINE),
        PYTHON_SCRIPT,
    ),
    ((".go",), re.compile(r"^func main\(\)", re.MULTILINE), "Program `{folder}`"),
    ((".rs",), re.compile(r"^(?:pub )?(?:async )?fn main\(", re.MULTILINE), "Program"),
    (
        (".java",),
        re.compile(r"^[ \t]*(?:public |final )*(?:static )?void main\s*\(", re.MULTILINE),
        "Program",
    ),
    ((".kt",), re.compile(r"^(?:suspend )?fun main\(", re.MULTILINE), "Program"),
    (
        (".cs",),
        re.compile(r"^[ \t]*(?:\w+ )*static (?:async )?\w+ Main\s*\(", re.MULTILINE),
        "Program",
    ),
    (
        (".c", ".cc", ".cpp", ".cxx"),
        re.compile(r"^(?:int|void)\s+main\s*\(", re.MULTILINE),
        "Program",
    ),
    ((".dart",), re.compile(r"^(?:void )?main\(", re.MULTILINE), "Program"),
    ((".swift",), re.compile(r"^@main\b", re.MULTILINE), "Program"),
    (
        (".js", ".mjs", ".cjs", ".ts", ".mts"),
        re.compile(r"^[ \t]*(?:app|server|httpServer|fastify)\.listen\(", re.MULTILINE),
        "Starts a web server",
    ),
    (
        (".js", ".jsx", ".ts", ".tsx"),
        re.compile(
            r"\b(?:createRoot|hydrateRoot|bootstrapApplication|bootstrapModule"
            r"|createApp)\([\w.]",
        ),
        "Starts the website",
    ),
]

# Some programs start in a file with a fixed name.
BY_PATH: list[tuple[re.Pattern, str]] = [
    (re.compile(r"(.*/)?Program\.cs"), "Program"),
    (re.compile(r"(.*/)?public/index\.php"), "Answers every web request"),
    (re.compile(r"(.*/)?config\.ru"), "Starts a web server"),
]
NEXT_HOME_PAGE = re.compile(r"(src/)?(app/(\([^/]*\)/|\[(lang|locale)\]/)*page|pages/index)\.[jt]sx?")

WEBSITE_SCRIPT = re.compile(r"<script\b[^>]{0,500}?\bsrc=[\"']([^\"']{1,500})[\"']", re.IGNORECASE)


def find_entry_points(files: list[SourceFile], packages: list[Package]) -> list[EntryPoint]:
    """Each file is listed once, for the first reason that is found."""
    by_path = {file.path: file for file in files}
    found: dict[str, EntryPoint] = {}
    for package in packages:
        for what, path, line in _declared(package, by_path):
            found.setdefault(path, _entry_point(what, path, line))

    in_code = [entry for file in files for entry in _in_code(file, by_path)]
    # Helper scripts come last, and files near the top of a repo before those deep inside.
    in_code.sort(key=lambda entry: (entry[0] == PYTHON_SCRIPT, entry[1].count("/")))
    for what, path, line in in_code:
        found.setdefault(path, _entry_point(what, path, line))
    return list(found.values())


def _declared(
    package: Package, files: dict[str, SourceFile]
) -> Iterator[tuple[str, str, int]]:
    """What a package file names: the path must be among the files that were read."""
    folder = posixpath.dirname(package.path)

    if package.kind == "npm":
        name = package.name or "this package"
        commands = package.data.get("bin")
        if isinstance(commands, str):
            commands = {name.split("/")[-1]: commands}
        for command, target in as_dict(commands).items():
            path = _find_script(folder, target, files)
            if path:
                yield f"Command `{command}`", path, 1
        main = package.data.get("main") or package.data.get("module") or "index.js"
        path = _find_script(folder, main, files)
        if path:
            yield f"What you get when you import `{name}`", path, 1
        if any(dependency.name == "next" for dependency in package.dependencies):
            for path in files:
                if NEXT_HOME_PAGE.fullmatch(posixpath.relpath(path, folder or ".")):
                    yield "Home page of the website", path, 1

    if package.kind == "Python":
        project = as_dict(package.data.get("project"))
        poetry = as_dict(as_dict(package.data.get("tool")).get("poetry"))
        scripts = as_dict(poetry.get("scripts")) | as_dict(project.get("scripts"))
        for command, target in scripts.items():
            module, _, function = (as_name(target) or "").partition(":")
            path = _find_module(module.strip(), files)
            if path:
                line = _definition_line(files[path].text, function.strip())
                yield f"Command `{command}`", path, line

    if package.kind == "Rust":
        name = package.name or "this crate"
        for file, what in (
            ("src/main.rs", f"Program `{name}`"),
            ("src/lib.rs", f"What you get when you use `{name}`"),
        ):
            path = posixpath.join(folder, file)
            if path in files:
                yield what, path, _definition_line(files[path].text, "main")


def _in_code(
    file: SourceFile, files: dict[str, SourceFile]
) -> Iterator[tuple[str, str, int]]:
    path = PurePosixPath(file.path)
    if path.name == "__main__.py":
        yield f"Runs with `python -m {path.parent.name}`", file.path, 1
    if path.suffix == ".html":
        for match in WEBSITE_SCRIPT.finditer(file.text):
            target = _find_script(str(path.parent), match[1], files)
            if target:
                yield "Starts the website", target, 1
    for pattern, what in BY_PATH:
        if pattern.fullmatch(file.path):
            yield what, file.path, 1
    if path.name == "build.rs":
        return  # Rust runs it while building
    for endings, pattern, what in IN_CODE:
        match = pattern.search(file.text) if path.suffix in endings else None
        if match:
            line = file.text.count("\n", 0, match.end()) + 1
            label = what.format(
                folder=path.parent.name, match=match[1] if match.groups() else ""
            )
            yield label.removesuffix(" ``"), file.path, line


def _find_script(folder: str, target: object, files: dict[str, SourceFile]) -> str | None:
    """Where a path in a package.json or HTML file leads. The ending may be missing."""
    if not isinstance(target, str) or not target or "://" in target:
        return None
    path = posixpath.normpath(posixpath.join(folder, target.lstrip("/")))
    return next((path + end for end in SCRIPT_ENDINGS if path + end in files), None)


def _find_module(module: str, files: dict[str, SourceFile]) -> str | None:
    """`flask.cli` -> `src/flask/cli.py`"""
    if not module:
        return None
    base = module.replace(".", "/")
    endings = (f"/{base}.py", f"/{base}/__init__.py")
    matches = [path for path in files if f"/{path}".endswith(endings)]
    return min(matches, key=len, default=None)


def _definition_line(text: str, name: str) -> int:
    keyword = r"(?:(?:pub )?(?:async )?(?:def|fn)|class)"
    pattern = rf"^{keyword} {re.escape(name)}\b|^{re.escape(name)}\s*[:=]"
    match = re.search(pattern, text, re.MULTILINE) if name else None
    return text.count("\n", 0, match.start()) + 1 if match else 1


def _entry_point(what: str, path: str, line: int) -> EntryPoint:
    return EntryPoint(
        what=what, source=Citation(path=path, start_line=line, end_line=line)
    )
