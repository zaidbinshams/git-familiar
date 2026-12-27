"""Picks the passages that explain a repo best.

A whole repo would be too much for one request. So Gemini gets the README, the package
files, the places where programs start, the code that does the main work, and then the
files that most others import.
"""

import re
from collections import Counter, defaultdict
from pathlib import PurePosixPath

from core.chunking import Chunk, split_file
from core.ingest.selection import SourceFile
from core.keywords import KeywordIndex
from core.languages import language_of
from core.overview.build import NOT_CODE, build_overview, is_side
from core.settings import ChunkSize

# About 40,000 tokens. Gemini's free tier allows 250,000 a minute, for questions too.
MAX_PASSAGES = 60
MAX_CHARACTERS = 160_000

README_CHUNKS = 2
MAX_PACKAGE_FILES = 3
MAX_ENTRY_POINTS = 4

# Finds the code that a request or a command goes through, and how many chunks to take.
# In a large project it is often far down in a file.
MAIN_WORK = {"handle request dispatch response": 4, "main run command process": 2}

# The second part of a file is as important as the beginning of the fifth file after it.
FILES_PER_LEVEL = 5

# These say little about how a project works.
SIDE_LANGUAGES = {"CSS", "HTML", "Dockerfile", "Makefile", "Shell", "PowerShell"}

README = re.compile(r"readme(\.\w+)?", re.IGNORECASE)
DESIGN_DOC = re.compile(r"(architecture|design|overview|internals)\.(md|rst|txt)", re.I)

# Lines that name other files, in most languages. The last part is for Go, where every
# import has a line of its own.
IMPORT = re.compile(
    r"^\s*(?:import|from|use|using|require|include|mod|pub mod|export .* from|#include)\b.*"
    r"|.*\brequire\(.*|.*\bimport\(.*"
    r"|^\s*(?:\w+ )?\"[\w./-]+\"$"
)
MAX_LINE_LENGTH = 300

# These names say nothing. Such a file is imported by the name of its folder.
FOLDER_FILES = {"index", "__init__", "mod", "main", "lib"}


def choose_passages(files: list[SourceFile], size: ChunkSize = ChunkSize()) -> list[Chunk]:
    """Return the most telling chunks, most important first."""
    chunks = {file.path: split_file(file, size) for file in files}
    overview = build_overview(files)
    wanted: list[Chunk] = []

    for file in files:
        path = PurePosixPath(file.path)
        if len(path.parts) == 1 and README.fullmatch(path.name):
            wanted.extend(chunks[file.path][:README_CHUNKS])
    for file in files:
        if DESIGN_DOC.fullmatch(PurePosixPath(file.path).name):
            wanted.extend(chunks[file.path][:1])
    for package in overview.package_files[:MAX_PACKAGE_FILES]:
        wanted.extend(chunks[package.source.path][:1])
    for entry in overview.entry_points[:MAX_ENTRY_POINTS]:
        line = entry.source.start_line
        wanted.extend(
            chunk
            for chunk in chunks[entry.source.path]
            if chunk.start_line <= line <= chunk.end_line
        )

    important = code_by_importance(files)
    code = [chunk for file in important for chunk in chunks[file.path]]
    if code:
        keywords = KeywordIndex(code)
        for text, count in MAIN_WORK.items():
            wanted.extend(code[position] for position in keywords.search(text)[:count])

    # Mostly the beginnings of files, and more of the important ones. In a small repo,
    # this covers all of the code.
    ranked = [
        (place + level * FILES_PER_LEVEL, chunk)
        for place, file in enumerate(important)
        for level, chunk in enumerate(chunks[file.path])
    ]
    ranked.sort(key=lambda item: item[0])
    wanted.extend(chunk for _, chunk in ranked)
    return _within_limits(wanted)


def code_by_importance(files: list[SourceFile]) -> list[SourceFile]:
    """Code files, those that most others import first.

    Each folder gets a share of the first places that fits its size. Otherwise the helpers
    of one folder could push out all of another.
    """
    code = [
        file
        for file in files
        if not is_side(file.path)
        and language_of(file.path) not in NOT_CODE | SIDE_LANGUAGES
    ]
    imported_by: Counter[str] = Counter()
    for file in code:
        imported_by.update(_imported_words(file.text))

    def importance(file: SourceFile) -> tuple[int, int]:
        path = PurePosixPath(file.path)
        name = path.parent.name if path.stem in FOLDER_FILES else path.stem
        return imported_by[name.lower()], file.size

    folders: dict[PurePosixPath, list[SourceFile]] = defaultdict(list)
    for file in sorted(code, key=importance, reverse=True):
        folders[PurePosixPath(file.path).parent].append(file)
    shares = [
        ((position + 0.5) / len(inside), file)
        for inside in folders.values()
        for position, file in enumerate(inside)
    ]
    shares.sort(key=lambda item: item[0])
    return [file for _, file in shares]


def _imported_words(text: str) -> set[str]:
    """Each word counts once per file, however often it is imported there."""
    words: set[str] = set()
    for line in text.split("\n"):
        if len(line) <= MAX_LINE_LENGTH and IMPORT.match(line):
            words.update(re.findall(r"\w+", line.lower()))
    return words


def _within_limits(wanted: list[Chunk]) -> list[Chunk]:
    chosen: list[Chunk] = []
    characters = 0
    for chunk in dict.fromkeys(wanted):  # Without repeated ones, in the same order
        if len(chosen) == MAX_PASSAGES:
            break
        if characters + len(chunk.text) <= MAX_CHARACTERS:
            chosen.append(chunk)
            characters += len(chunk.text)
    return chosen
