import pytest

from core.ingest.errors import RepoTooLarge
from core.ingest.selection import Kind, SourceFile, fit_to_limits, is_license, kind_of
from core.settings import Limits


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("src/main.py", Kind.CODE),
        ("requirements.txt", Kind.CODE),
        ("src/latest.py", Kind.CODE),  # Ends in "test", but is not a test
        ("src/history.py", Kind.CODE),  # Code, not a changelog
        ("README.md", Kind.DOCS),
        ("docs/conf.py", Kind.DOCS),
        ("tests/helpers.py", Kind.TEST),
        ("app/test_main.py", Kind.TEST),
        ("context_test.go", Kind.TEST),
        ("src/App.test.tsx", Kind.TEST),
        ("spec/user_spec.rb", Kind.TEST),
        ("CHANGES.rst", Kind.CHANGELOG),
        ("docs/release-notes.md", Kind.CHANGELOG),
    ],
)
def test_recognizes_what_a_file_is_for(path, kind):
    assert kind_of(path) is kind


def make_files(*paths: str) -> list[SourceFile]:
    return [SourceFile(path, "x" * 10, 10) for path in paths]


def paths(files: list[SourceFile]) -> list[str]:
    return [file.path for file in files]


def test_the_least_important_files_are_left_out_first():
    files = make_files(
        "CHANGELOG.md", "docs/guide.md", "README.md", "tests/test_a.py", "src/a.py"
    )

    fitting, left_out = fit_to_limits(files, Limits(max_text_bytes=30))

    assert paths(fitting) == ["src/a.py", "README.md", "docs/guide.md"]
    assert paths(left_out) == ["tests/test_a.py", "CHANGELOG.md"]


def test_nothing_is_left_out_when_everything_fits():
    files = make_files("a.py", "tests/test_a.py", "CHANGELOG.md")

    assert fit_to_limits(files, Limits()) == (files, [])


@pytest.mark.parametrize("limits", [Limits(max_text_bytes=19), Limits(max_files=1)])
def test_code_is_never_left_out(limits):
    with pytest.raises(RepoTooLarge):
        fit_to_limits(make_files("a.py", "b.py"), limits)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("LICENSE", True),
        ("docs/LICENCE.md", True),
        ("COPYING", True),
        ("LICENSE-APACHE", True),
        ("LICENSE.MIT.txt", True),
        ("license.py", False),
        ("license_check.go", False),
        ("licenses.txt", False),
    ],
)
def test_recognizes_license_texts(path, expected):
    assert is_license(path) is expected
