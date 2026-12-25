import pytest

from core.ingest.archive import read_archive
from core.ingest.errors import GitHubUnavailable, RepoTooLarge
from core.settings import Limits
from tests.builders import make_archive


def test_reads_the_files_of_an_archive():
    archive = make_archive({"src/main.py": "print('hi')\n", "README.md": "# Hello\n"})

    files = read_archive(archive, Limits())

    # GitHub's outer folder is not part of the path.
    assert [(file.path, file.text) for file in files.kept] == [
        ("README.md", "# Hello\n"),
        ("src/main.py", "print('hi')\n"),
    ]


def test_ignores_links():
    archive = make_archive({"a.py": "a = 1"}, links={"b.py": "/etc/passwd"})

    files = read_archive(archive, Limits())

    assert [file.path for file in files.kept] == ["a.py"]


@pytest.mark.parametrize(
    "limits", [Limits(max_archive_entries=1), Limits(max_unpacked_bytes=19)]
)
def test_an_archive_over_a_limit_is_refused(limits):
    # Both limits count junk too, because it also has to be unpacked.
    archive = make_archive({"a.py": "x" * 10, "dist/b.js": "x" * 10})
    read_archive(archive, Limits())  # Fine with the normal limits

    with pytest.raises(RepoTooLarge):
        read_archive(archive, limits)


def test_a_damaged_download_is_explained():
    archive = make_archive({"a.py": "x = 1\n" * 5000})

    for damaged in (b"not an archive", archive[: len(archive) // 2]):
        with pytest.raises(GitHubUnavailable):
            read_archive(damaged, Limits())
