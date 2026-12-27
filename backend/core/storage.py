"""Saves indexed repos, so that they survive a restart.

Works with a plain SQLite file, or with Turso (SQLite in the cloud). Both understand
the same commands. All methods block, so call them in a thread from async code.
"""

import json
import sqlite3
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from core.chunking import Chunk
from core.ingest.collector import RepoFiles
from core.ingest.github import RepoName
from core.ingest.selection import SourceFile
from core.languages import language_of

# AUTOINCREMENT never gives out a number twice. Otherwise a late vector for a deleted
# chunk could end up at a new chunk.
SCHEMA = (
    """
CREATE TABLE IF NOT EXISTS repos (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    owner           TEXT NOT NULL COLLATE NOCASE,
    name            TEXT NOT NULL COLLATE NOCASE,
    commit_id       TEXT NOT NULL,
    embedding_model TEXT NOT NULL,  -- vectors of different models can't be compared
    created_at      TEXT NOT NULL,  -- when it was last downloaded: UTC, ISO 8601
    skipped         TEXT NOT NULL,  -- JSON: reason -> number of files
    is_complete     INTEGER NOT NULL DEFAULT 0  -- 1 once all files and chunks are saved
)
""",
    """
CREATE TABLE IF NOT EXISTS files (
    repo_id INTEGER NOT NULL,
    path    TEXT NOT NULL,
    text    TEXT NOT NULL,
    PRIMARY KEY (repo_id, path)
)
""",
    """
CREATE TABLE IF NOT EXISTS chunks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_id    INTEGER NOT NULL,
    path       TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    end_line   INTEGER NOT NULL,
    text       TEXT NOT NULL
)
""",
    """
CREATE TABLE IF NOT EXISTS vectors (
    chunk_id INTEGER PRIMARY KEY,
    vector   BLOB NOT NULL
)
""",
    """
CREATE TABLE IF NOT EXISTS guides (
    repo_id INTEGER PRIMARY KEY,
    guide   TEXT NOT NULL  -- JSON, see core/guide/models.py
)
""",
    """
CREATE TABLE IF NOT EXISTS diagrams (
    repo_id INTEGER PRIMARY KEY,
    diagram TEXT NOT NULL  -- JSON, see core/diagram/models.py. "null" if there is none
)
""",
    """
CREATE TABLE IF NOT EXISTS embedded_per_day (
    day    TEXT PRIMARY KEY,
    chunks INTEGER NOT NULL
)
""",
    "CREATE INDEX IF NOT EXISTS repos_by_name ON repos (owner, name)",
    "CREATE INDEX IF NOT EXISTS chunks_by_repo ON chunks (repo_id)",
)

# Turso needs one web request per command, so each command inserts many rows.
MAX_ROWS_PER_INSERT = 100
MAX_CHARACTERS_PER_INSERT = 500_000

# Gemini's daily limits start again at midnight in California.
QUOTA_TIME_ZONE = ZoneInfo("America/Los_Angeles")


class StorageError(Exception):
    """The database could not be reached or gave an error."""


@dataclass(frozen=True)
class StoredRepo:
    id: int
    repo: RepoName
    commit: str
    embedding_model: str
    downloaded_at: datetime
    skipped: dict[str, int]  # Reason -> number of files
    file_count: int
    chunk_count: int
    embedded_count: int  # How many chunks have a vector

    @property
    def is_ready(self) -> bool:
        return self.embedded_count == self.chunk_count


@dataclass(frozen=True)
class StoredChunk:
    id: int
    chunk: Chunk


class Storage:
    """Create one with `Storage.local` or `Storage.turso`."""

    def __init__(self, connect: Callable[[], Any], error: type[Exception]):
        self._connect = connect
        self._error = error  # What the driver raises when something goes wrong
        self._has_tables = False

    @classmethod
    def local(cls, file: Path) -> "Storage":
        def connect() -> sqlite3.Connection:
            file.parent.mkdir(parents=True, exist_ok=True)
            return sqlite3.connect(file)

        return cls(connect, sqlite3.Error)

    @classmethod
    def turso(cls, url: str, token: str) -> "Storage":
        # Imported here, so that local use doesn't need the package.
        import turso_serverless

        return cls(
            lambda: turso_serverless.connect(url, auth_token=token),
            turso_serverless.Error,
        )

    def save_repo(
        self,
        repo: RepoName,
        commit: str,
        files: RepoFiles,
        chunks: list[Chunk],
        embedding_model: str,
    ) -> StoredRepo:
        """Save a new version of a repo.

        Chunks that didn't change keep their vector, so only the others have to be
        embedded. If this is interrupted, nothing changes for readers. An older version
        that is ready stays in use until `delete_older_versions` is called.
        """
        in_use = self.find_repo(repo, embedding_model)
        with self._open() as db:
            repo_id = db.execute(
                "INSERT INTO repos"
                " (owner, name, commit_id, embedding_model, created_at, skipped)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    repo.owner,
                    repo.name,
                    commit,
                    embedding_model,
                    datetime.now(UTC).isoformat(),
                    json.dumps(Counter(files.skipped.values())),
                ),
            ).lastrowid
            _insert(
                db,
                "files (repo_id, path, text)",
                [(repo_id, file.path, file.text) for file in files.kept],
            )
            _insert(
                db,
                "chunks (repo_id, path, start_line, end_line, text)",
                [(repo_id, c.path, c.start_line, c.end_line, c.text) for c in chunks],
            )
            # From here on it is all or nothing.
            _copy_vectors(db, repo, embedding_model, repo_id)
            keep = [repo_id, in_use.id] if in_use and in_use.is_ready else [repo_id]
            _delete_versions(db, repo, keep)
            db.execute("UPDATE repos SET is_complete = 1 WHERE id = ?", (repo_id,))

        saved = self.find_newest(repo, embedding_model)
        if saved is None:
            raise StorageError("The repo was not saved.")
        return saved

    def find_repo(self, repo: RepoName, embedding_model: str) -> StoredRepo | None:
        """The version to use: the newest one that is ready, or else the newest one.

        Upper and lower case don't matter, as on GitHub. Vectors of another model can't
        be searched, so those versions are left out.
        """
        versions = self._find_versions(repo, embedding_model)
        ready = (version for version in versions if version.is_ready)
        return next(ready, versions[0] if versions else None)

    def find_newest(self, repo: RepoName, embedding_model: str) -> StoredRepo | None:
        """The version to work on. It may not be ready yet."""
        versions = self._find_versions(repo, embedding_model)
        return versions[0] if versions else None

    def _find_versions(self, repo: RepoName, embedding_model: str) -> list[StoredRepo]:
        """Newest first. There are two while a repo is being updated."""
        with self._open() as db:
            rows = db.execute(
                "SELECT id, owner, name, commit_id, embedding_model, created_at, skipped,"
                " (SELECT count(*) FROM files WHERE repo_id = repos.id),"
                " (SELECT count(*) FROM chunks WHERE repo_id = repos.id),"
                " (SELECT count(*) FROM chunks JOIN vectors ON chunk_id = chunks.id"
                "  WHERE repo_id = repos.id)"
                " FROM repos WHERE owner = ? AND name = ? AND embedding_model = ?"
                " AND is_complete = 1 ORDER BY id DESC",
                (repo.owner, repo.name, embedding_model),
            ).fetchall()
        return [_to_repo(*row) for row in rows]

    def delete_older_versions(self, saved: StoredRepo) -> None:
        """Call this once the new version is ready."""
        with self._open() as db:
            _delete_versions(db, saved.repo, keep_ids=[saved.id])

    def delete_repo(self, repo: RepoName) -> None:
        """Remove everything that is saved about a repo."""
        with self._open() as db:
            _delete_versions(db, repo, keep_ids=[])

    def mark_downloaded(self, repo_id: int) -> None:
        """Note that this version was still the newest one just now."""
        with self._open() as db:
            db.execute(
                "UPDATE repos SET created_at = ? WHERE id = ?",
                (datetime.now(UTC).isoformat(), repo_id),
            )

    def chunks_without_vector(self, repo_id: int, limit: int) -> list[StoredChunk]:
        """The next chunks to embed, in order. Empty once the repo is ready."""
        with self._open() as db:
            rows = db.execute(
                "SELECT id, path, start_line, end_line, text FROM chunks"
                " WHERE repo_id = ? AND id NOT IN (SELECT chunk_id FROM vectors)"
                " ORDER BY id LIMIT ?",
                (repo_id, limit),
            ).fetchall()
        return [_to_chunk(*row) for row in rows]

    def save_vectors(self, vectors: dict[int, bytes]) -> None:
        """Save new vectors by the id of their chunk, and count them for today."""
        with self._open() as db:
            db.execute(
                "INSERT INTO embedded_per_day VALUES (?, ?)"
                " ON CONFLICT (day) DO UPDATE SET chunks = chunks + excluded.chunks",
                (_today(), len(vectors)),
            )
            _insert(db, "vectors (chunk_id, vector)", list(vectors.items()))

    def count_embedded_today(self) -> int:
        with self._open() as db:
            row = db.execute(
                "SELECT chunks FROM embedded_per_day WHERE day = ?", (_today(),)
            ).fetchone()
        return row[0] if row else 0

    def load_vectors(self, repo_id: int) -> list[tuple[StoredChunk, bytes]]:
        """Every chunk that has a vector, together with it, in order."""
        with self._open() as db:
            rows = db.execute(
                "SELECT id, path, start_line, end_line, text, vector"
                " FROM chunks JOIN vectors ON chunk_id = id"
                " WHERE repo_id = ? ORDER BY id",
                (repo_id,),
            ).fetchall()
        return [(_to_chunk(*row), vector) for *row, vector in rows]

    def read_file(self, repo_id: int, path: str) -> str | None:
        with self._open() as db:
            row = db.execute(
                "SELECT text FROM files WHERE repo_id = ? AND path = ?", (repo_id, path)
            ).fetchone()
        return row[0] if row else None

    def read_files(self, repo_id: int) -> list[SourceFile]:
        """Every file of the repo, by path."""
        with self._open() as db:
            rows = db.execute(
                "SELECT path, text FROM files WHERE repo_id = ? ORDER BY path", (repo_id,)
            ).fetchall()
        return [SourceFile(path, text, len(text.encode())) for path, text in rows]

    def save_guide(self, repo_id: int, guide: str) -> None:
        self._save_for_repo("guides (repo_id, guide)", repo_id, guide)

    def read_guide(self, repo_id: int) -> str | None:
        return self._read_for_repo("SELECT guide FROM guides", repo_id)

    def save_diagram(self, repo_id: int, diagram: str) -> None:
        self._save_for_repo("diagrams (repo_id, diagram)", repo_id, diagram)

    def read_diagram(self, repo_id: int) -> str | None:
        return self._read_for_repo("SELECT diagram FROM diagrams", repo_id)

    def _save_for_repo(self, target: str, repo_id: int, text: str) -> None:
        """Does nothing if the repo was updated or deleted in the meantime.

        `target` becomes part of the command, so it must never come from a user.
        """
        with self._open() as db:
            db.execute(
                f"INSERT OR REPLACE INTO {target} SELECT id, ? FROM repos WHERE id = ?",
                (text, repo_id),
            )

    def _read_for_repo(self, select: str, repo_id: int) -> str | None:
        with self._open() as db:
            row = db.execute(f"{select} WHERE repo_id = ?", (repo_id,)).fetchone()
        return row[0] if row else None

    @contextmanager
    def _open(self) -> Iterator[Any]:
        """Open a connection. Commits at the end, but not after an error."""
        try:
            with closing(self._connect()) as db:
                if not self._has_tables:
                    for command in SCHEMA:
                        db.execute(command)
                    self._has_tables = True
                yield db
                db.commit()
        except self._error as error:
            raise StorageError("Saved repos are not available right now.") from error


def _today() -> str:
    return datetime.now(QUOTA_TIME_ZONE).date().isoformat()


def _to_repo(
    repo_id: int,
    owner: str,
    name: str,
    commit: str,
    embedding_model: str,
    downloaded_at: str,
    skipped: str,
    *counts: int,
) -> StoredRepo:
    return StoredRepo(
        repo_id,
        RepoName(owner, name),
        commit,
        embedding_model,
        datetime.fromisoformat(downloaded_at),
        json.loads(skipped),
        *counts,
    )


def _to_chunk(
    chunk_id: int, path: str, start_line: int, end_line: int, text: str
) -> StoredChunk:
    return StoredChunk(
        chunk_id, Chunk(path, language_of(path), start_line, end_line, text)
    )


def _insert(db: Any, target: str, rows: list[tuple]) -> None:
    """Insert rows in batches, and commit each one.

    `target` is the table with its columns. It becomes part of the command, so it must
    never contain anything from a user.
    """
    for batch in _batches(rows):
        one_row = f"({', '.join('?' * len(batch[0]))})"
        db.execute(
            f"INSERT INTO {target} VALUES {', '.join([one_row] * len(batch))}",
            [value for row in batch for value in row],
        )
        db.commit()


def _batches(rows: Iterable[tuple]) -> Iterator[list[tuple]]:
    batch: list[tuple] = []
    size = 0
    for row in rows:
        row_size = sum(len(value) for value in row if isinstance(value, (str, bytes)))
        is_full = len(batch) == MAX_ROWS_PER_INSERT
        if batch and (is_full or size + row_size > MAX_CHARACTERS_PER_INSERT):
            yield batch
            batch, size = [], 0
        batch.append(row)
        size += row_size
    if batch:
        yield batch


def _copy_vectors(db: Any, repo: RepoName, embedding_model: str, new_id: int) -> None:
    """Reuse the vectors of chunks that are in an older version too.

    A vector is made from the path and the text of a chunk, so it stays right when the
    chunk only moved to other lines.
    """
    db.execute(
        "INSERT INTO vectors (chunk_id, vector)"
        " SELECT new.id, min(vector) FROM chunks AS new"
        " JOIN chunks AS old ON old.path = new.path AND old.text = new.text"
        " JOIN vectors ON chunk_id = old.id"
        " WHERE new.repo_id = ? AND old.repo_id IN"
        " (SELECT id FROM repos WHERE owner = ? AND name = ?"
        "  AND embedding_model = ? AND id <> ?)"
        " GROUP BY new.id",
        (new_id, repo.owner, repo.name, embedding_model, new_id),
    )


def _delete_versions(db: Any, repo: RepoName, keep_ids: list[int]) -> None:
    """Remove versions of a repo, and what an interrupted save left behind."""
    marks = ", ".join("?" * len(keep_ids))
    ids = f"SELECT id FROM repos WHERE owner = ? AND name = ? AND id NOT IN ({marks})"
    values = (repo.owner, repo.name, *keep_ids)
    db.execute(
        "DELETE FROM vectors WHERE chunk_id IN"
        f" (SELECT id FROM chunks WHERE repo_id IN ({ids}))",
        values,
    )
    db.execute(f"DELETE FROM chunks WHERE repo_id IN ({ids})", values)
    db.execute(f"DELETE FROM files WHERE repo_id IN ({ids})", values)
    db.execute(f"DELETE FROM guides WHERE repo_id IN ({ids})", values)
    db.execute(f"DELETE FROM diagrams WHERE repo_id IN ({ids})", values)
    db.execute(f"DELETE FROM repos WHERE id IN ({ids})", values)
