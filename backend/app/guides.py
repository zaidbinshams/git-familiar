"""Writes guides when someone asks for one, and saves them for everyone."""

import asyncio

from core.guide.models import Guide
from core.guide.write import write_guide
from core.providers.base import ChatModel
from core.storage import Storage, StoredRepo


class Guides:
    def __init__(self, storage: Storage, chat: ChatModel):
        self._storage = storage
        self._chat = chat
        self._writing: dict[int, asyncio.Task[Guide]] = {}  # By repo id

    async def find(self, saved: StoredRepo) -> Guide | None:
        text = await asyncio.to_thread(self._storage.read_guide, saved.id)
        return Guide.model_validate_json(text) if text else None

    def is_writing(self, saved: StoredRepo) -> bool:
        return saved.id in self._writing

    async def write(self, saved: StoredRepo) -> Guide:
        """Visitors who ask at the same time share one guide.

        It is finished and saved even if the visitor leaves the page.
        """
        task = self._writing.get(saved.id)
        if task is None:
            task = asyncio.create_task(self._write(saved))
            self._writing[saved.id] = task
            task.add_done_callback(lambda _: self._writing.pop(saved.id, None))
        return await asyncio.shield(task)

    async def _write(self, saved: StoredRepo) -> Guide:
        files = await asyncio.to_thread(self._storage.read_files, saved.id)
        guide = await write_guide(str(saved.repo), files, self._chat)
        text = guide.model_dump_json()
        await asyncio.to_thread(self._storage.save_guide, saved.id, text)
        return guide
