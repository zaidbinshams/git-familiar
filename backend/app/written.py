"""Guides and diagrams: written when someone asks for one, and saved for everyone."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import TypeAdapter

from core.ingest.selection import SourceFile
from core.providers.base import ChatModel
from core.storage import Storage, StoredRepo

# Gets the name of the repo, its files and the model that writes.
type Write[T] = Callable[[str, list[SourceFile], ChatModel], Awaitable[T]]


@dataclass(frozen=True)
class Found[T]:
    """Tells "nobody has asked for it yet" from a result that is None."""

    value: T


class Written[T]:
    def __init__(
        self,
        kind: Any,
        storage: Storage,
        read: Callable[[int], str | None],
        save: Callable[[int, str], None],
        write: Write[T],
        chat: ChatModel,
        is_current: Callable[[T], bool] = lambda _: True,
    ):
        """`read` and `save` are methods of the storage. They use the repo's id.

        What is not `is_current` counts as not written yet.
        """
        self._json: TypeAdapter[T] = TypeAdapter(kind)
        self._storage = storage
        self._read = read
        self._save = save
        self._write = write
        self._chat = chat
        self._is_current = is_current
        self._writing: dict[int, asyncio.Task[T]] = {}  # By repo id

    async def find(self, saved: StoredRepo) -> Found[T] | None:
        text = await asyncio.to_thread(self._read, saved.id)
        if not text:
            return None
        value = self._json.validate_json(text)
        return Found(value) if self._is_current(value) else None

    def is_writing(self, saved: StoredRepo) -> bool:
        return saved.id in self._writing

    async def write(self, saved: StoredRepo) -> T:
        """Visitors who ask at the same time share one result.

        It is finished and saved even if the visitor leaves the page.
        """
        task = self._writing.get(saved.id)
        if task is None:
            task = asyncio.create_task(self._write_and_save(saved))
            self._writing[saved.id] = task
            task.add_done_callback(lambda _: self._writing.pop(saved.id, None))
        return await asyncio.shield(task)

    async def _write_and_save(self, saved: StoredRepo) -> T:
        files = await asyncio.to_thread(self._storage.read_files, saved.id)
        result = await self._write(str(saved.repo), files, self._chat)
        text = self._json.dump_json(result).decode()
        await asyncio.to_thread(self._save, saved.id, text)
        return result


async def find_or_write[T](
    written: Written[T], saved: StoredRepo, limiter: Any, visitor: str
) -> T:
    """Only what is really new counts for the limit, and only if it works."""
    found = await written.find(saved)
    if found:
        return found.value
    if written.is_writing(saved):
        return await written.write(saved)
    limiter.add(visitor)
    try:
        return await written.write(saved)
    except Exception:
        limiter.undo(visitor)
        raise
