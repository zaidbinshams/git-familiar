import asyncio

import numpy as np
import pytest

from core.chunking import Chunk
from core.indexing import embed_missing_chunks
from core.ingest.collector import RepoFiles
from core.ingest.github import RepoName
from core.ingest.selection import SourceFile
from core.providers.base import ProviderBusy
from core.storage import Storage

REPO = RepoName("a", "b")


class FakeEmbedder:
    """Every vector holds the line number of its chunk."""

    model = "fake"
    batch_size = 2

    def __init__(self, fail_at_call: int | None = None):
        self.calls = 0
        self.fail_at_call = fail_at_call

    async def embed_chunks(self, chunks: list[Chunk]) -> np.ndarray:
        self.calls += 1
        if self.calls == self.fail_at_call:
            raise ProviderBusy("busy")
        return np.array([[chunk.start_line, 0] for chunk in chunks], dtype="float32")

    async def embed_question(self, question: str) -> np.ndarray:
        raise NotImplementedError


@pytest.fixture
def storage(tmp_path) -> Storage:
    storage = Storage.local(tmp_path / "test.db")
    chunks = [Chunk("a.py", "Python", n, n, f"line {n}") for n in range(1, 6)]
    files = RepoFiles([SourceFile("a.py", "text", 4)])
    storage.save_repo(REPO, "abc", files, chunks, "fake")
    return storage


def saved_numbers(storage: Storage) -> list[tuple[int, float]]:
    """The line number of each chunk, next to the one in its vector."""
    rows = storage.load_vectors(storage.find_repo(REPO).id)
    return [
        (stored.chunk.start_line, np.frombuffer(vector, dtype="float32")[0])
        for stored, vector in rows
    ]


def test_every_chunk_gets_its_own_vector(storage):
    embedder = FakeEmbedder()

    asyncio.run(embed_missing_chunks(storage, embedder, storage.find_repo(REPO).id))

    assert storage.find_repo(REPO).is_ready
    assert saved_numbers(storage) == [(n, n) for n in range(1, 6)]
    assert embedder.calls == 3  # 2 + 2 + 1


def test_goes_on_where_it_stopped(storage):
    repo_id = storage.find_repo(REPO).id
    with pytest.raises(ProviderBusy):
        asyncio.run(embed_missing_chunks(storage, FakeEmbedder(fail_at_call=2), repo_id))
    assert storage.find_repo(REPO).embedded_count == 2

    embedder = FakeEmbedder()
    asyncio.run(embed_missing_chunks(storage, embedder, repo_id))

    assert embedder.calls == 2  # Only the missing 3 chunks
    assert saved_numbers(storage) == [(n, n) for n in range(1, 6)]
