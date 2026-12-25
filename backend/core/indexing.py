"""Makes a saved repo searchable."""

import asyncio

from core.providers.base import Embedder
from core.storage import Storage


async def embed_missing_chunks(
    storage: Storage, embedder: Embedder, repo_id: int
) -> None:
    """Embed every chunk that has no vector yet, and save after each batch.

    If this stops halfway, calling it again goes on where it stopped.
    """
    while chunks := await asyncio.to_thread(
        storage.chunks_without_vector, repo_id, embedder.batch_size
    ):
        vectors = await embedder.embed_chunks([stored.chunk for stored in chunks])
        rows = {
            stored.id: vector.tobytes()
            for stored, vector in zip(chunks, vectors, strict=True)
        }
        await asyncio.to_thread(storage.save_vectors, rows)
