"""Puts together the overview of a repo, from the files that were read."""

from collections import Counter
from pathlib import PurePosixPath

from core.answers.models import Citation
from core.ingest.selection import Kind, SourceFile, kind_of
from core.languages import OTHER, language_of
from core.overview.commands import find_documented_commands, find_scripts
from core.overview.entry_points import find_entry_points
from core.overview.known import KNOWN
from core.overview.models import (
    Folder,
    Language,
    Overview,
    PackageFile,
    Technology,
)
from core.overview.packages import Package, read_package

NOT_CODE = {
    "Markdown", "reStructuredText", "TeX", "JSON", "YAML", "TOML", "XML", "INI", OTHER,
}

# These folders show how to use a project. They say little about the project itself.
SIDE_FOLDERS = {
    "example", "examples", "sample", "samples", "demo", "demos", "fixtures", "benchmarks",
}

PURPOSES = {
    ".github": "settings for GitHub", "docs": "documentation", "doc": "documentation",
    "test": "tests", "tests": "tests", "__tests__": "tests", "spec": "tests",
    "e2e": "tests", "example": "examples", "examples": "examples", "samples": "examples",
    "benchmarks": "speed tests", "scripts": "scripts", "migrations": "database changes",
    ".devcontainer": "development container", ".vscode": "settings for VS Code",
}  # fmt: skip

FOLDER_LEVELS = 2


def build_overview(files: list[SourceFile]) -> Overview:
    # Without tests, docs and examples, unless the repo has nothing else.
    main_files = [file for file in files if not _is_side(file.path)] or files
    packages = [package for file in main_files if (package := read_package(file))]
    packages = [package for package in packages if package.name or package.dependencies]
    packages.sort(key=lambda package: (package.path.count("/"), package.path))
    return Overview(
        languages=_languages(files),
        technologies=_technologies(files, packages),
        entry_points=find_entry_points(main_files, packages),
        commands=find_documented_commands(files),
        scripts=find_scripts(main_files, packages),
        folders=_folders(files, FOLDER_LEVELS),
        package_files=[_package_file(package) for package in packages],
    )


def _is_side(path: str) -> bool:
    # Deeper down, "samples" can be part of a Java package, for example.
    top_folders = PurePosixPath(path.lower()).parts[:-1][:3]
    return kind_of(path) is not Kind.CODE or bool(SIDE_FOLDERS.intersection(top_folders))


def _code_lines(files: list[SourceFile]) -> Counter[str]:
    """Language -> lines of code, without blank ones."""
    lines: Counter[str] = Counter()
    for file in files:
        language = language_of(file.path)
        if language not in NOT_CODE:
            lines[language] += sum(1 for line in file.text.split("\n") if line.strip())
    return +lines  # Without languages that have no lines


def _languages(files: list[SourceFile]) -> list[Language]:
    lines = _code_lines(files)
    total = lines.total()
    return [
        Language(name=name, lines=count, percent=round(100 * count / total, 1))
        for name, count in lines.most_common()
    ]


def _technologies(files: list[SourceFile], packages: list[Package]) -> list[Technology]:
    """The best-known frameworks and tools, each with the line that shows its use."""
    found: dict[str, Technology] = {}
    own_names = {package.name.lower() for package in packages if package.name}
    for package in packages:
        for dependency in package.dependencies:
            if dependency.name in own_names:
                continue  # Such as extra parts of the project itself, for its tests
            if known := KNOWN[package.kind].get(dependency.name):
                name, what = known
                technology = Technology(
                    name=name,
                    what=what,
                    only_for_development=dependency.is_dev,
                    source=_line(package.path, dependency.line),
                )
                # One package may need for real what another only needs for its tests.
                if name not in found or (
                    found[name].only_for_development and not dependency.is_dev
                ):
                    found[name] = technology

    for file in files:
        path = PurePosixPath(file.path)
        if language_of(file.path) == "Dockerfile":
            name, what = "Docker", "containers"
        elif path.match(".github/workflows/*.y*ml"):
            name, what = "GitHub Actions", "automation"
        else:
            continue
        found.setdefault(
            name,
            Technology(
                name=name, what=what, only_for_development=False, source=_line(file.path, 1)
            ),
        )
    return sorted(found.values(), key=lambda technology: technology.only_for_development)


def _package_file(package: Package) -> PackageFile:
    return PackageFile(
        kind=package.kind,
        name=package.name,
        dependency_count=len({dependency.name for dependency in package.dependencies}),
        source=_line(package.path, package.name_line),
    )


def _folders(files: list[SourceFile], levels: int, parent: str = "") -> list[Folder]:
    """The folders directly inside `parent`, by name."""
    if levels == 0:
        return []
    inside: dict[str, list[SourceFile]] = {}
    for file in files:
        name, slash, _ = file.path.removeprefix(parent).partition("/")
        if slash:
            inside.setdefault(parent + name + "/", []).append(file)

    folders = []
    for prefix, own_files in sorted(inside.items()):
        prefix = _skip_empty_levels(prefix, own_files)
        path = prefix.removesuffix("/")
        languages = _code_lines(own_files).most_common(1)
        folders.append(
            Folder(
                path=path,
                file_count=len(own_files),
                language=languages[0][0] if languages else None,
                purpose=PURPOSES.get(PurePosixPath(path.lower()).name),
                folders=_folders(own_files, levels - 1, prefix),
            )
        )
    return folders


def _skip_empty_levels(prefix: str, files: list[SourceFile]) -> str:
    """`src/` that only holds `flask/` becomes `src/flask/`, as on GitHub."""
    while True:
        names = {file.path.removeprefix(prefix).partition("/")[:2] for file in files}
        if len(names) != 1:
            return prefix
        [(name, slash)] = names
        if not slash:
            return prefix
        prefix += name + "/"


def _line(path: str, line: int) -> Citation:
    return Citation(path=path, start_line=line, end_line=line)
