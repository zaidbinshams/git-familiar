import pytest

from core.ingest.filters import SkipReason, read_text, skip_by_path
from core.settings import Limits


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("node_modules/react/index.js", SkipReason.DEPENDENCY),
        ("web/Node_Modules/react/index.js", SkipReason.DEPENDENCY),
        ("vendor/lib/a.go", SkipReason.DEPENDENCY),
        ("packages/app/dist/index.js", SkipReason.BUILD_OUTPUT),
        ("out/index.html", SkipReason.BUILD_OUTPUT),
        ("package-lock.json", SkipReason.LOCKFILE),
        ("backend/poetry.lock", SkipReason.LOCKFILE),
        ("go.sum", SkipReason.LOCKFILE),
        ("static/jquery.min.js", SkipReason.MINIFIED),
        ("static/app.js.map", SkipReason.MINIFIED),
        ("logo.svg", SkipReason.DATA),
        ("docs/demo.GIF", SkipReason.BINARY),
        ("analysis.ipynb", SkipReason.DATA),
    ],
)
def test_skips_junk(path, reason):
    assert skip_by_path(path, 100, Limits()) is reason


@pytest.mark.parametrize(
    "path",
    [
        "src/main.py",
        "README.md",
        "Dockerfile",
        "package.json",
        ".github/workflows/ci.yml",
        "build/build-validation.js",  # Real code, although the folder is called build
        "src/out/printer.ts",
        "src/vendor.py",  # A file, not a folder
        "src/lock.py",
    ],
)
def test_keeps_useful_files(path):
    assert skip_by_path(path, 100, Limits()) is None


def test_skips_only_files_over_the_size_limit():
    limits = Limits(max_file_bytes=10)

    assert skip_by_path("a.py", 10, limits) is None
    assert skip_by_path("a.py", 11, limits) is SkipReason.TOO_LARGE


@pytest.mark.parametrize(
    "content",
    [
        b"PNG\x00\x01",
        b"\xff\xfe\xfa",
        b"version https://git-lfs.github.com/spec/v1\noid sha256:123\n",
    ],
)
def test_recognizes_files_that_are_not_text(content):
    assert read_text("file", content) is SkipReason.BINARY


def test_recognizes_minified_code_without_min_in_its_name():
    assert read_text("app.js", b"var a=1;" * 1000) is SkipReason.MINIFIED


def test_long_lines_are_fine_in_prose():
    assert read_text("README.md", b"word " * 1000) == "word " * 1000


def test_drops_the_invisible_mark_some_editors_add():
    assert read_text("a.py", b"\xef\xbb\xbfprint()") == "print()"


def test_windows_line_endings_become_normal_ones():
    assert read_text("a.py", b"a = 1\r\nb = 2\r\n") == "a = 1\nb = 2\n"
