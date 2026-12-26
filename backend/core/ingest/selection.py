"""Makes a repo fit the limits: code first, then docs, then tests, then changelogs."""

import re
from dataclasses import dataclass
from enum import IntEnum
from pathlib import PurePosixPath

from core.ingest.errors import RepoTooLarge
from core.settings import Limits


@dataclass(frozen=True)
class SourceFile:
    path: str  # From the root of the repo, such as src/main.py
    text: str
    size: int  # In bytes


class Kind(IntEnum):
    """What a file is for. When space runs out, the lowest numbers stay."""

    CODE = 0  # Also settings, scripts and anything else that isn't listed below
    DOCS = 1
    TEST = 2
    CHANGELOG = 3


DOCS_FOLDERS = {"docs", "doc", "documentation"}
DOCS_ENDINGS = {".md", ".mdx", ".rst", ".adoc"}
TEST_FOLDERS = {"test", "tests", "__tests__", "spec", "specs", "e2e"}

# test_app.py, conftest.py, app_test.go, app_spec.rb, app.test.ts, app.spec.ts
TEST_NAME = re.compile(r"(test_.+|conftest|.+[._](test|spec))\.[a-z]+")
CHANGELOG_NAME = re.compile(r"(changelog|changes|history|release[-_]?notes)(\.[a-z]+)?")

# LICENSE, LICENSE.txt, COPYING, LICENSE-APACHE, but not license.py
LICENSE_NAME = re.compile(
    r"((un)?licen[sc]e|copying)([-_.](mit|apache|bsd|[al]?gpl|mpl|isc|cc)[\w.-]*)?"
    r"(\.(txt|md|rst))?"
)


def is_license(path: str) -> bool:
    return LICENSE_NAME.fullmatch(PurePosixPath(path.lower()).name) is not None


def kind_of(path: str) -> Kind:
    file = PurePosixPath(path.lower())
    folders = file.parts[:-1]

    if CHANGELOG_NAME.fullmatch(file.name) and file.suffix in DOCS_ENDINGS | {"", ".txt"}:
        return Kind.CHANGELOG
    if TEST_FOLDERS.intersection(folders) or TEST_NAME.fullmatch(file.name):
        return Kind.TEST
    if DOCS_FOLDERS.intersection(folders) or file.suffix in DOCS_ENDINGS:
        return Kind.DOCS
    return Kind.CODE


def fit_to_limits(
    files: list[SourceFile], limits: Limits
) -> tuple[list[SourceFile], list[SourceFile]]:
    """Return the files that fit and the files that don't.

    Code is never left out. If the code alone is too much, the repo is refused.
    """
    fitting: list[SourceFile] = []
    left_out: list[SourceFile] = []
    size = 0

    for file in sorted(files, key=_importance):
        fits = (
            size + file.size <= limits.max_text_bytes
            and len(fitting) < limits.max_files
        )
        if fits:
            fitting.append(file)
            size += file.size
        elif kind_of(file.path) is Kind.CODE:
            raise RepoTooLarge(
                "This repo is too large. Even without tests and docs, it has more than"
                f" {limits.max_text_bytes // 1_000_000} MB of code"
                f" or {limits.max_files:,} files."
            )
        else:
            left_out.append(file)

    return fitting, left_out


def _importance(file: SourceFile) -> tuple[Kind, int, str]:
    """Files near the top of a repo, such as the main README, come first."""
    return kind_of(file.path), file.path.count("/"), file.path
