import pytest

from core.ingest.collector import FileCollector, RepoFiles
from core.ingest.errors import NothingToRead
from core.ingest.filters import SkipReason
from core.settings import Limits


def collect(files: dict[str, bytes], limits: Limits = Limits()) -> RepoFiles:
    collector = FileCollector(limits)
    for path, content in files.items():
        collector.add(path, len(content), lambda: content)
    return collector.finish()


def kept_paths(files: RepoFiles) -> list[str]:
    return [file.path for file in files.kept]


def test_keeps_code_and_says_why_the_rest_was_skipped():
    files = collect(
        {
            "src/main.py": b"print('hi')",
            "README.md": b"# Hello",
            "src/__init__.py": b"\n",  # Empty, so not worth mentioning
            "node_modules/a/index.js": b"junk",
            "data.bin": b"\x00",
        }
    )

    assert kept_paths(files) == ["README.md", "src/main.py"]
    assert files.skipped == {
        "node_modules/a/index.js": SkipReason.DEPENDENCY,
        "data.bin": SkipReason.BINARY,
    }


def test_junk_is_never_read():
    def fail() -> bytes:
        raise AssertionError("This file should not be read.")

    collector = FileCollector(Limits())
    collector.add("a.py", 5, lambda: b"a = 1")
    collector.add("node_modules/a.js", 5, fail)

    assert kept_paths(collector.finish()) == ["a.py"]


def test_a_large_file_is_skipped_but_the_rest_is_kept():
    files = collect(
        {"big.py": b"x" * 11, "small.py": b"x" * 10}, Limits(max_file_bytes=10)
    )

    assert kept_paths(files) == ["small.py"]
    assert files.skipped == {"big.py": SkipReason.TOO_LARGE}


def test_docs_are_left_out_when_space_runs_out():
    files = collect(
        {
            "docs/a.md": b"x" * 6,
            "src/b.py": b"x" * 6,
            "README.md": b"x" * 4,
            "dist/c.js": b"x" * 500,  # Junk doesn't count towards the limit
        },
        Limits(max_text_bytes=10),
    )

    assert kept_paths(files) == ["README.md", "src/b.py"]
    assert files.skipped == {
        "docs/a.md": SkipReason.NO_SPACE,
        "dist/c.js": SkipReason.BUILD_OUTPUT,
    }


def test_leaving_files_out_early_gives_the_same_result():
    contents = {f"docs/{number}.md": b"x" * 10 for number in range(9)}
    contents["z.py"] = b"x" * 10

    at_the_end = collect(contents, Limits(max_text_bytes=30))
    early = collect(contents, Limits(max_text_bytes=30, max_held_bytes=40))

    assert early == at_the_end
    assert "z.py" in kept_paths(early)


def test_a_repo_with_only_junk_is_refused():
    with pytest.raises(NothingToRead):
        collect({"logo.png": b"PNG\x00"})
