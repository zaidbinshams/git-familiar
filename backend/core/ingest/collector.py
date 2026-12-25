"""Gathers the files worth reading, wherever they come from.

It only needs a path, a size and a way to read the content. That works for a
downloaded archive, and would work for a folder on someone's computer too.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from core.ingest.errors import NothingToRead
from core.ingest.filters import SkipReason, read_text, skip_by_path
from core.ingest.selection import SourceFile, fit_to_limits
from core.settings import Limits


@dataclass
class RepoFiles:
    kept: list[SourceFile] = field(default_factory=list)
    skipped: dict[str, SkipReason] = field(default_factory=dict)  # By path


class FileCollector:
    """Call `add` for every file, then `finish` once."""

    def __init__(self, limits: Limits):
        self._limits = limits
        self._files = RepoFiles()
        self._held_bytes = 0

    def add(self, path: str, size: int, read: Callable[[], bytes]) -> None:
        """Keep the file or note why not. Junk is never read."""
        reason = skip_by_path(path, size, self._limits)
        if reason:
            self._files.skipped[path] = reason
            return

        content = read()
        text = read_text(path, content)
        if isinstance(text, SkipReason):
            self._files.skipped[path] = text
            return
        if not text.strip():
            return  # Empty, such as most __init__.py files

        self._files.kept.append(SourceFile(path, text, len(content)))
        self._held_bytes += len(content)
        # Normally this is only needed at the end. Doing it in between as well stops
        # a repo with a huge amount of docs from filling the memory.
        if self._held_bytes > self._limits.max_held_bytes:
            self._leave_out_what_does_not_fit()

    def finish(self) -> RepoFiles:
        self._leave_out_what_does_not_fit()
        if not self._files.kept:
            raise NothingToRead("This repo has no code or text files to read.")
        self._files.kept.sort(key=lambda file: file.path)
        return self._files

    def _leave_out_what_does_not_fit(self) -> None:
        self._files.kept, left_out = fit_to_limits(self._files.kept, self._limits)
        for file in left_out:
            self._files.skipped[file.path] = SkipReason.NO_SPACE
        self._held_bytes = sum(file.size for file in self._files.kept)
