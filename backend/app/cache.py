"""Keeps what was made from the last few repos in memory."""

import asyncio
from collections.abc import Callable

from app.errors import RepoNotReady
from core.storage import StoredRepo


class RepoCache[T]:
    def __init__(self, load: Callable[[int], list], build: Callable[[list], T], size: int):
        """`load` gets rows from the database by repo id, and `build` uses them."""
        self._load = load
        self._build = build
        self._size = size
        self._items: dict[int, T] = {}  # By repo id, least recently used first
        self._lock = asyncio.Lock()

    async def get(self, saved: StoredRepo) -> T:
        """A repo gets a new id with every update, so nothing here gets outdated."""
        # The lock stops two requests at the same moment from doing the work twice.
        async with self._lock:
            item = self._items.pop(saved.id, None)
            if item is None:
                rows = await asyncio.to_thread(self._load, saved.id)
                if not rows:  # An update replaced this version a moment ago
                    raise RepoNotReady()
                # This takes a moment for a large repo on a small server.
                item = await asyncio.to_thread(self._build, rows)
            self._items[saved.id] = item
            while len(self._items) > self._size:
                del self._items[next(iter(self._items))]
            return item
