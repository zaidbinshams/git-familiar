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

from core.chunking import Chunk
from core.ingest.collector import RepoFiles
from core.ingest.github import RepoName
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
    created_at      TEXT NOT NULL,  -- UTC, ISO 8601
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
    "CREATE INDEX IF NOT EXISTS repos_by_name ON repos (owner, name)",
    "CREATE INDEX IF NOT EXISTS chunks_by_repo ON chunks (repo_id)",
)

# Turso needs one web request per command, so each command inserts many rows.
MAX_ROWS_PER_INSERT = 100
MAX_CHARACTERS_PER_INSERT = 500_000


class StorageError(Exception):
    """The database could not be reached or gave an error."""


@dataclass(frozen=True)
class StoredRepo:
    id: int
    repo: RepoName
    commit: str
    embedding_model: str
    created_at: datetime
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
        """Save a repo without vectors, in place of an older version of it.

        The older version stays until everything is saved. If this is interrupted,
        nothing changes for readers.
        """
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
            _delete_other_versions(db, repo, keep_id=repo_id)
            db.execute("UPDATE repos SET is_complete = 1 WHERE id = ?", (repo_id,))

        saved = self.find_repo(repo)
        if saved is None:
            raise StorageError("The repo was not saved.")
        return saved

    def find_repo(self, repo: RepoName) -> StoredRepo | None:
        """Upper and lower case don't matter, as on GitHub."""
        with self._open() as db:
            row = db.execute(
                "SELECT id, owner, name, commit_id, embedding_model, created_at, skipped,"
                " (SELECT count(*) FROM files WHERE repo_id = repos.id),"
                " (SELECT count(*) FROM chunks WHERE repo_id = repos.id),"
                " (SELECT count(*) FROM chunks JOIN vectors ON chunk_id = chunks.id"
                "  WHERE repo_id = repos.id)"
                " FROM repos WHERE owner = ? AND name = ? AND is_complete = 1",
                (repo.owner, repo.name),
            ).fetchone()
        if row is None:
            return None
        repo_id, owner, name, commit, model, created_at, skipped, *counts = row
        return StoredRepo(
            repo_id,
            RepoName(owner, name),
            commit,
            model,
            datetime.fromisoformat(created_at),
            json.loads(skipped),
            *counts,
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
        """Save vectors by the id of their chunk."""
        with self._open() as db:
            _insert(db, "vectors (chunk_id, vector)", list(vectors.items()))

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


def _delete_other_versions(db: Any, repo: RepoName, keep_id: int) -> None:
    """Remove older versions, and what an interrupted save left behind."""
    others = "SELECT id FROM repos WHERE owner = ? AND name = ? AND id <> ?"
    values = (repo.owner, repo.name, keep_id)
    db.execute(
        "DELETE FROM vectors WHERE chunk_id IN"
        f" (SELECT id FROM chunks WHERE repo_id IN ({others}))",
        values,
    )
    db.execute(f"DELETE FROM chunks WHERE repo_id IN ({others})", values)
    db.execute(f"DELETE FROM files WHERE repo_id IN ({others})", values)
    db.execute(f"DELETE FROM repos WHERE id IN ({others})", values)
