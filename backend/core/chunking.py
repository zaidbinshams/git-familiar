"""Splits files into chunks: the pieces that are searched and cited.

A chunk is a run of whole lines from one file. The splitter knows no programming
language. It looks for blank lines and indentation, which separate functions and
sections in nearly all of them.
"""

import math
from dataclasses import dataclass

from core.ingest.selection import SourceFile, is_license
from core.languages import language_of
from core.settings import ChunkSize


@dataclass(frozen=True)
class Chunk:
    path: str
    language: str
    start_line: int  # Counted from 1, as on GitHub
    end_line: int  # This line is included
    text: str


def split_lines(text: str) -> list[str]:
    """Split like GitHub counts lines.

    Python's own splitlines() also splits at rare characters such as form feeds, and
    every line number after one would be wrong.
    """
    return text.removesuffix("\n").split("\n")


def split_file(file: SourceFile, size: ChunkSize) -> list[Chunk]:
    """Split a file into chunks, in order. Only blank lines can be missing, and
    the rest of a license."""
    language = language_of(file.path)
    lines = split_lines(file.text)
    chunks = []
    start = 0  # Positions count from 0. They become line numbers at the very end.

    while start < len(lines):
        end = _find_end(lines, start, size)
        if end == start:
            # One huge line. Its pieces all point to the same line.
            for piece in _split_text(lines[start], size.max_characters):
                chunks.append(Chunk(file.path, language, start + 1, start + 1, piece))
            start += 1
            continue

        chunk = _make_chunk(file.path, language, lines, start, end)
        if chunk:
            chunks.append(chunk)
        if end == len(lines):
            break
        # A short chunk shares fewer lines, so that we always move forward.
        shared_start = end - min(size.overlap_lines, (end - start) // 4)
        # Before a long line there may be no room to share any. The next chunk would
        # then only repeat the end of this one.
        has_room = _find_end(lines, shared_start, size) > end
        start = shared_start if has_room else end

    # The top says which license it is. The rest is the same in thousands of repos, costs
    # quota, and only gets in the way of finding code.
    return chunks[:1] if is_license(file.path) else chunks


def _find_end(lines: list[str], start: int, size: ChunkSize) -> int:
    """Return the position just after the last line of the chunk.

    This is `start` itself if not even one line fits.
    """
    limit = start
    characters = 0
    while limit < len(lines) and limit - start < size.max_lines:
        characters += len(lines[limit]) + 1  # The line break counts too
        # The +1 is for the last line, which has no line break in the chunk.
        if characters > size.max_characters + 1:
            break
        limit += 1

    if limit in (start, len(lines)):
        return limit  # Nothing fits, or the whole rest of the file

    # Cut at the best place in the second half, and at the last one if several are
    # equally good.
    middle = start + (limit - start) // 2 + 1
    return max(
        range(middle, limit + 1),
        key=lambda position: (_cut_quality(lines, position), position),
    )


def _cut_quality(lines: list[str], position: int) -> float:
    """Rate a cut just before this line. Higher is better.

    The best cuts come after a blank line, before a line with little indentation: a
    new function is better than a new method, and both are better than a new
    paragraph inside a function.
    """
    line = lines[position]
    after_blank = not lines[position - 1].strip()
    if not line.strip() or not after_blank:
        return -math.inf
    indentation = len(line) - len(line.lstrip())
    return -indentation


def _make_chunk(
    path: str, language: str, lines: list[str], start: int, end: int
) -> Chunk | None:
    """Leave out blank lines at both ends. Return None if nothing is left."""
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    if start == end:
        return None
    return Chunk(path, language, start + 1, end, "\n".join(lines[start:end]))


def _split_text(text: str, length: int) -> list[str]:
    return [text[i : i + length] for i in range(0, len(text), length)]
