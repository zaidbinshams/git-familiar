import socket
import sqlite3

import pytest
from pydantic import SecretStr

from app import storage as app_storage
from app.config import Settings
from app.storage import open_storage
from core import storage as storage_module
from core.chunking import Chunk
from core.ingest.collector import RepoFiles
from core.ingest.filters import SkipReason
from core.ingest.github import RepoName
from core.ingest.selection import SourceFile
from core.storage import Storage, StorageError

REPO = RepoName("Octocat", "Hello")
MODEL = "test-model"


@pytest.fixture
def storage(tmp_path) -> Storage:
    return Storage.local(tmp_path / "new folder" / "test.db")


def make_files(*names: str) -> RepoFiles:
    return RepoFiles([SourceFile(name, f"text of {name}", 10) for name in names])


def make_chunks(count: int, path: str = "a.py") -> list[Chunk]:
    return [Chunk(path, "Python", n, n, f"line {n}") for n in range(1, count + 1)]


def test_a_saved_repo_can_be_found_again(storage):
    files = make_files("a.py", "b.py")
    files.skipped = {
        "x.lock": SkipReason.LOCKFILE,
        "y.lock": SkipReason.LOCKFILE,
        "z.png": SkipReason.BINARY,
    }

    saved = storage.save_repo(REPO, "abc", files, make_chunks(3), MODEL)

    assert storage.find_repo(RepoName("octocat", "HELLO")) == saved
    assert saved.repo == REPO
    assert (saved.commit, saved.embedding_model) == ("abc", MODEL)
    assert (saved.file_count, saved.chunk_count, saved.embedded_count) == (2, 3, 0)
    assert saved.skipped == {"lockfile": 2, "not text": 1}
    assert not saved.is_ready


def test_an_unknown_repo_or_file_is_none(storage):
    assert storage.find_repo(REPO) is None

    saved = storage.save_repo(REPO, "abc", make_files("a.py"), make_chunks(1), MODEL)
    assert storage.read_file(saved.id, "a.py") == "text of a.py"
    assert storage.read_file(saved.id, "missing.py") is None


def test_embedding_can_stop_and_go_on_later(storage):
    chunks = make_chunks(5)
    repo_id = storage.save_repo(REPO, "abc", make_files("a.py"), chunks, MODEL).id

    first = storage.chunks_without_vector(repo_id, limit=2)
    assert [stored.chunk for stored in first] == chunks[:2]
    storage.save_vectors({stored.id: b"\x01\x02" for stored in first})

    rest = storage.chunks_without_vector(repo_id, limit=100)
    assert [stored.chunk for stored in rest] == chunks[2:]
    assert not storage.find_repo(REPO).is_ready

    storage.save_vectors({stored.id: b"\x03\x04" for stored in rest})
    assert storage.chunks_without_vector(repo_id, limit=100) == []
    assert storage.find_repo(REPO).is_ready
    assert storage.load_vectors(repo_id) == [
        *((stored, b"\x01\x02") for stored in first),
        *((stored, b"\x03\x04") for stored in rest),
    ]


def test_saving_again_replaces_only_the_same_repo(storage):
    other = RepoName("someone", "else")
    storage.save_repo(other, "1", make_files("o.py"), make_chunks(1), MODEL)
    old = storage.save_repo(REPO, "1", make_files("a.py"), make_chunks(2), MODEL)
    old_chunks = storage.chunks_without_vector(old.id, limit=10)
    storage.save_vectors({stored.id: b"\x01" for stored in old_chunks})

    new = storage.save_repo(REPO, "2", make_files("b.py"), make_chunks(3), MODEL)

    assert (new.commit, new.chunk_count, new.embedded_count) == ("2", 3, 0)
    assert storage.read_file(old.id, "a.py") is None
    assert storage.load_vectors(old.id) == []
    assert storage.find_repo(other).chunk_count == 1


def test_an_interrupted_save_changes_nothing(storage, monkeypatch):
    old = storage.save_repo(REPO, "1", make_files("a.py"), make_chunks(2), MODEL)

    def fail(*_, **__):
        raise sqlite3.OperationalError("connection lost")

    with monkeypatch.context() as patch:
        patch.setattr(storage_module, "_delete_other_versions", fail)
        with pytest.raises(StorageError):
            storage.save_repo(REPO, "2", make_files("b.py"), make_chunks(3), MODEL)
    assert storage.find_repo(REPO) == old

    # The next save also removes what the interrupted one left behind.
    storage.save_repo(REPO, "3", make_files("c.py"), make_chunks(1), MODEL)
    with storage._open() as db:
        assert db.execute("SELECT commit_id FROM repos").fetchall() == [("3",)]
        assert db.execute("SELECT path FROM files").fetchall() == [("c.py",)]
        assert db.execute("SELECT count(*) FROM chunks").fetchone() == (1,)


def test_many_rows_need_few_commands(tmp_path):
    """Turso needs a web request for each command, so 1,000 would take minutes."""
    commands = []

    def connect() -> sqlite3.Connection:
        db = sqlite3.connect(tmp_path / "test.db")
        db.set_trace_callback(commands.append)
        return db

    storage = Storage(connect, sqlite3.Error)
    saved = storage.save_repo(REPO, "1", make_files("a.py"), make_chunks(1000), MODEL)

    assert saved.chunk_count == 1000
    assert len(commands) < 60


def test_large_rows_are_split_over_more_commands(storage, monkeypatch):
    monkeypatch.setattr(storage_module, "MAX_CHARACTERS_PER_INSERT", 20)

    files = make_files("a.py", "b.py", "c.py")
    saved = storage.save_repo(REPO, "1", files, make_chunks(1), MODEL)

    assert saved.file_count == 3


def test_database_problems_are_explained(tmp_path):
    (tmp_path / "broken.db").write_text("this is not a database, but a text file")

    with pytest.raises(StorageError):
        Storage.local(tmp_path / "broken.db").find_repo(REPO)


def test_an_unreachable_turso_database_is_explained():
    settings = Settings(
        turso_database_url="http://127.0.0.1:1", turso_auth_token=SecretStr("x")
    )

    with pytest.raises(StorageError):
        open_storage(settings).find_repo(REPO)


def test_the_settings_choose_the_local_file(tmp_path):
    settings = Settings(turso_database_url="", local_database=tmp_path / "mine.db")

    open_storage(settings).find_repo(REPO)

    assert (tmp_path / "mine.db").exists()


def test_a_silent_turso_server_does_not_block_forever(monkeypatch):
    before = socket.getdefaulttimeout()
    monkeypatch.setattr(app_storage, "TURSO_TIMEOUT_SECONDS", 0.2)
    try:
        # Accepts connections, but never answers.
        with socket.create_server(("127.0.0.1", 0)) as server:
            url = f"http://127.0.0.1:{server.getsockname()[1]}"
            storage = open_storage(Settings(turso_database_url=url))
            with pytest.raises(StorageError):
                storage.find_repo(REPO)
    finally:
        socket.setdefaulttimeout(before)
