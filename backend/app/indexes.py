"""Keeps the search indexes of a few repos in memory."""

import asyncio

from app.errors import RepoNotReady
from core.search import ChunkIndex
from core.storage import Storage, StoredRepo

# One repo needs about 8 MB at most.
MAX_INDEXES = 10


class IndexCache:
    def __init__(self, storage: Storage):
        self._storage = storage
        self._indexes: dict[int, ChunkIndex] = {}  # By repo id, least recently used first
        self._lock = asyncio.Lock()

    async def get(self, saved: StoredRepo) -> ChunkIndex:
        """The repo must be ready. A repo gets a new id with every update."""
        # The lock stops two questions at the same moment from loading it twice.
        async with self._lock:
            index = self._indexes.pop(saved.id, None)
            if index is None:
                rows = await asyncio.to_thread(self._storage.load_vectors, saved.id)
                if not rows:  # An update replaced this version a moment ago
                    raise RepoNotReady()
                # Counting the words of a large repo takes a moment on a small server.
                index = await asyncio.to_thread(ChunkIndex, rows)
            self._indexes[saved.id] = index
            while len(self._indexes) > MAX_INDEXES:
                del self._indexes[next(iter(self._indexes))]
            return index
