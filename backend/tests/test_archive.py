import pytest

from app.ingest import limits
from app.ingest.archive import read_archive
from app.ingest.errors import GitHubUnavailable, NothingToRead, RepoTooLarge
from app.ingest.filters import SkipReason
from tests.builders import make_archive


def test_keeps_code_and_says_why_the_rest_was_skipped():
    files = read_archive(
        make_archive(
            {
                "src/main.py": "print('hi')\n",
                "README.md": "# Hello\n",
                "node_modules/a/index.js": "junk",
                "logo.png": b"PNG\x00",
            }
        )
    )

    assert [(file.path, file.text) for file in files.kept] == [
        ("README.md", "# Hello\n"),
        ("src/main.py", "print('hi')\n"),
    ]
    assert files.skipped == {
        "node_modules/a/index.js": SkipReason.DEPENDENCY,
        "logo.png": SkipReason.BINARY,
    }


def test_leaves_out_empty_files_and_links():
    files = read_archive(
        make_archive({"a.py": "a = 1", "__init__.py": "\n"}, links={"b.py": "/etc/passwd"})
    )

    assert [file.path for file in files.kept] == ["a.py"]


def test_a_large_file_is_skipped_but_the_rest_is_kept(monkeypatch):
    monkeypatch.setattr(limits, "MAX_FILE_BYTES", 10)

    files = read_archive(make_archive({"big.py": "x" * 11, "small.py": "x" * 10}))

    assert [file.path for file in files.kept] == ["small.py"]
    assert files.skipped == {"big.py": SkipReason.TOO_LARGE}


@pytest.mark.parametrize(
    ("limit", "value"),
    [
        ("MAX_TEXT_BYTES", 19),
        ("MAX_FILES", 1),
        ("MAX_ARCHIVE_ENTRIES", 1),
        ("MAX_UNPACKED_BYTES", 19),
    ],
)
def test_a_repo_over_a_limit_is_refused(monkeypatch, limit, value):
    archive = make_archive({"a.py": "x" * 10, "b.py": "x" * 10})
    read_archive(archive)  # Fine with the normal limits

    monkeypatch.setattr(limits, limit, value)
    with pytest.raises(RepoTooLarge):
        read_archive(archive)


def test_docs_and_tests_are_left_out_when_space_runs_out(monkeypatch):
    monkeypatch.setattr(limits, "MAX_TEXT_BYTES", 10)

    files = read_archive(
        make_archive({"docs/a.md": "x" * 6, "src/b.py": "x" * 6, "README.md": "x" * 4})
    )

    assert [file.path for file in files.kept] == ["README.md", "src/b.py"]
    assert files.skipped == {"docs/a.md": SkipReason.NO_SPACE}


def test_leaving_files_out_early_gives_the_same_result(monkeypatch):
    monkeypatch.setattr(limits, "MAX_TEXT_BYTES", 30)
    archive = make_archive(
        {f"docs/{number}.md": "x" * 10 for number in range(9)} | {"z.py": "x" * 10}
    )
    at_the_end = read_archive(archive)

    monkeypatch.setattr(limits, "MAX_HELD_BYTES", 40)
    assert read_archive(archive) == at_the_end
    assert "z.py" in [file.path for file in at_the_end.kept]


def test_junk_does_not_count_towards_the_text_limit(monkeypatch):
    monkeypatch.setattr(limits, "MAX_TEXT_BYTES", 10)

    files = read_archive(make_archive({"a.py": "x" * 10, "dist/b.js": "x" * 500}))

    assert len(files.kept) == 1


def test_a_repo_with_only_junk_is_refused():
    with pytest.raises(NothingToRead):
        read_archive(make_archive({"logo.png": b"PNG\x00"}))


def test_a_damaged_download_is_explained():
    archive = make_archive({"a.py": "x = 1\n" * 5000})

    for damaged in (b"not an archive", archive[: len(archive) // 2]):
        with pytest.raises(GitHubUnavailable):
            read_archive(damaged)
