"""Decides which files are junk for someone who wants to understand the code.

This assumes the files were committed, so most build output and all private files are
already gone. For a folder on someone's computer, apply its .gitignore first.
"""

from enum import StrEnum
from pathlib import PurePosixPath

from core.settings import Limits


class SkipReason(StrEnum):
    DEPENDENCY = "installed or copied from another project"
    BUILD_OUTPUT = "build output"
    LOCKFILE = "lockfile"
    MINIFIED = "minified"
    DATA = "data, drawing or notebook"
    BINARY = "not text"
    TOO_LARGE = "file too large"
    NO_SPACE = "left out to make room for the code"


# Skipped wherever they are. All names are compared in lower case.
DEPENDENCY_FOLDERS = {
    "node_modules", "bower_components", "vendor", "third_party", "3rdparty",
    "site-packages", ".venv", "venv", ".yarn",
}
BUILD_FOLDERS = {
    "dist", "coverage", "__pycache__", ".next", ".nuxt", ".svelte-kit", ".gradle",
}

# Skipped only at the top. Deeper down, such a folder is often real code. "build" is not
# listed, because many repos keep their build scripts there. Output is usually minified.
TOP_BUILD_FOLDERS = {"out", "target"}

LOCKFILES = {
    "package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "bun.lockb",
    "packages.lock.json", "gradle.lockfile", "go.sum",
}

# Well-known files that aren't text. Any others are recognized by their content.
BINARY_ENDINGS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz", ".jar",
    ".mp3", ".mp4", ".webm", ".ttf", ".woff", ".woff2",
}
DATA_ENDINGS = {".svg", ".csv", ".tsv", ".ipynb", ".snap", ".geojson"}

# Only these can be minified. Long lines are normal in other files, such as Markdown.
MINIFIABLE_ENDINGS = {".js", ".mjs", ".cjs", ".css", ".html", ".json"}
MINIFIED_LINE_LENGTH = 300  # On average, over the whole file

GIT_LFS_START = b"version https://git-lfs.github.com/"


def skip_by_path(path: str, size: int, limits: Limits) -> SkipReason | None:
    """Check what is known before reading the file."""
    file = PurePosixPath(path.lower())
    folders = file.parts[:-1]

    if DEPENDENCY_FOLDERS.intersection(folders):
        return SkipReason.DEPENDENCY
    if BUILD_FOLDERS.intersection(folders):
        return SkipReason.BUILD_OUTPUT
    if folders and folders[0] in TOP_BUILD_FOLDERS:
        return SkipReason.BUILD_OUTPUT
    if file.name in LOCKFILES or file.suffix == ".lock":
        return SkipReason.LOCKFILE
    if file.name.endswith((".min.js", ".min.css", ".map")):
        return SkipReason.MINIFIED
    if file.suffix in BINARY_ENDINGS:
        return SkipReason.BINARY
    if file.suffix in DATA_ENDINGS:
        return SkipReason.DATA
    if size > limits.max_file_bytes:
        return SkipReason.TOO_LARGE
    return None


def read_text(path: str, content: bytes) -> str | SkipReason:
    """Return the text of the file, or the reason to skip it."""
    # Git LFS leaves a short note in place of a large file.
    if b"\0" in content or content.startswith(GIT_LFS_START):
        return SkipReason.BINARY
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return SkipReason.BINARY

    line_count = text.count("\n") + 1
    can_be_minified = PurePosixPath(path.lower()).suffix in MINIFIABLE_ENDINGS
    if can_be_minified and len(text) / line_count > MINIFIED_LINE_LENGTH:
        return SkipReason.MINIFIED
    return text.replace("\r\n", "\n")  # Windows line endings
