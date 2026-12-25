"""Unpacks a repo in memory, keeping only the files worth reading.

Nothing is written to disk, so a strange path in an archive can't do any harm.
"""

import io
import tarfile
import zlib
from dataclasses import dataclass, field

from app.ingest import limits
from app.ingest.errors import GitHubUnavailable, NothingToRead, RepoTooLarge
from app.ingest.filters import SkipReason, read_text, skip_by_path
from app.ingest.selection import SourceFile, fit_to_limits


@dataclass
class RepoFiles:
    kept: list[SourceFile] = field(default_factory=list)
    skipped: dict[str, SkipReason] = field(default_factory=dict)  # By path

    def leave_out_what_does_not_fit(self) -> None:
        self.kept, left_out = fit_to_limits(self.kept)
        for file in left_out:
            self.skipped[file.path] = SkipReason.NO_SPACE


def read_archive(archive: bytes) -> RepoFiles:
    """Unpack a .tar.gz from GitHub. This blocks, so call it in a thread."""
    try:
        # "r|gz" reads from start to end without going back, so each limit is
        # checked before the file it is about gets unpacked.
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r|gz") as tar:
            files = _read_files(tar)
    except (tarfile.TarError, zlib.error, EOFError, OSError) as error:
        raise GitHubUnavailable("The download from GitHub was damaged.") from error

    if not files.kept:
        raise NothingToRead("This repo has no code or text files to read.")
    files.kept.sort(key=lambda file: file.path)
    return files


def _read_files(tar: tarfile.TarFile) -> RepoFiles:
    files = RepoFiles()
    entries = unpacked_bytes = held_bytes = 0

    for entry in tar:
        entries += 1
        unpacked_bytes += entry.size
        if entries > limits.MAX_ARCHIVE_ENTRIES:
            raise RepoTooLarge(
                "This repo is too large: it has more than"
                f" {limits.MAX_ARCHIVE_ENTRIES:,} files and folders."
            )
        if unpacked_bytes > limits.MAX_UNPACKED_BYTES:
            raise RepoTooLarge(
                "This repo is too large: it is over"
                f" {limits.MAX_UNPACKED_BYTES // 1_000_000} MB when unpacked."
            )

        # Leaves out folders, and links that point to another file.
        if not entry.isfile():
            continue

        # GitHub puts everything in one folder, such as name-commit/src/main.py.
        path = entry.name.partition("/")[2]
        reason = skip_by_path(path, entry.size)
        if reason:
            files.skipped[path] = reason
            continue

        content = tar.extractfile(entry).read()
        text = read_text(path, content)
        if isinstance(text, SkipReason):
            files.skipped[path] = text
            continue
        if not text.strip():
            continue  # Empty, such as most __init__.py files

        files.kept.append(SourceFile(path, text, len(content)))
        held_bytes += len(content)
        # Normally this is only needed at the end. Doing it in between as well stops
        # a repo with a huge amount of docs from filling the memory.
        if held_bytes > limits.MAX_HELD_BYTES:
            files.leave_out_what_does_not_fit()
            held_bytes = sum(file.size for file in files.kept)

    files.leave_out_what_does_not_fit()
    return files
