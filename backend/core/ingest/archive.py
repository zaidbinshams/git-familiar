"""Unpacks a downloaded repo in memory.

Nothing is written to disk, so a strange path in an archive can't do any harm.
"""

import io
import tarfile
import zlib

from core.ingest.collector import FileCollector, RepoFiles
from core.ingest.errors import GitHubUnavailable, RepoTooLarge
from core.settings import Limits


def read_archive(archive: bytes, limits: Limits) -> RepoFiles:
    """Unpack a .tar.gz from GitHub. This blocks, so call it in a thread."""
    collector = FileCollector(limits)
    try:
        # "r|gz" reads from start to end without going back, so each limit is
        # checked before the file it is about gets unpacked.
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r|gz") as tar:
            _collect(tar, collector, limits)
    except (tarfile.TarError, zlib.error, EOFError, OSError) as error:
        raise GitHubUnavailable("The download from GitHub was damaged.") from error
    return collector.finish()


def _collect(tar: tarfile.TarFile, collector: FileCollector, limits: Limits) -> None:
    entries = unpacked_bytes = 0

    for entry in tar:
        entries += 1
        unpacked_bytes += entry.size
        if entries > limits.max_archive_entries:
            raise RepoTooLarge(
                "This repo is too large: it has more than"
                f" {limits.max_archive_entries:,} files and folders."
            )
        if unpacked_bytes > limits.max_unpacked_bytes:
            raise RepoTooLarge(
                "This repo is too large: it is over"
                f" {limits.max_unpacked_bytes // 1_000_000} MB when unpacked."
            )

        # Leaves out folders, and links that point to another file.
        if entry.isfile():
            # GitHub puts everything in one folder, such as name-commit/src/main.py.
            path = entry.name.partition("/")[2]
            collector.add(path, entry.size, lambda: tar.extractfile(entry).read())
