import pytest

from core.languages import OTHER, language_of


@pytest.mark.parametrize(
    ("path", "language"),
    [
        ("src/main.py", "Python"),
        ("src/App.TSX", "TypeScript"),
        ("Dockerfile", "Dockerfile"),
        ("deploy/Dockerfile.dev", "Dockerfile"),
        ("Makefile", "Makefile"),
        ("docs/README.md", "Markdown"),
        ("LICENSE", OTHER),
        (".gitignore", OTHER),
    ],
)
def test_recognizes_the_language(path, language):
    assert language_of(path) == language
