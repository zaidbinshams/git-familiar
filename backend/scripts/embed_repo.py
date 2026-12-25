"""Add vectors to a repo that was saved with save_repo. Run from backend/:

    .venv/bin/python -m scripts.embed_repo owner/name

Uses the real Gemini API: one of about 1,000 free requests a day for every chunk. You
can stop it with Ctrl+C. The next run goes on where it stopped.
"""

import asyncio
import sys

from app.config import settings
from app.providers import create_embedder
from app.storage import open_storage
from core.indexing import embed_missing_chunks
from core.ingest.errors import IngestError
from core.ingest.github import parse_repo_url
from core.providers.base import ProviderError
from core.storage import StorageError


async def main(url: str) -> None:
    storage = open_storage(settings)
    repo = parse_repo_url(url)
    saved = storage.find_repo(repo)
    embedder = create_embedder(settings)
    if saved is None or saved.embedding_model != embedder.model:
        sys.exit("Save this repo first, with scripts.save_repo.")

    work = asyncio.create_task(embed_missing_chunks(storage, embedder, saved.id))
    while not work.done():
        saved = storage.find_repo(repo)
        print(f"\r{saved.embedded_count} of {saved.chunk_count} chunks", end="", flush=True)
        await asyncio.wait([work], timeout=2)
    print()
    await work  # Raises the error, if there was one
    print(f"All {saved.chunk_count} chunks are ready to search.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        asyncio.run(main(sys.argv[1]))
    except (IngestError, ProviderError, StorageError) as error:
        sys.exit(f"{type(error).__name__}: {error}")
    except KeyboardInterrupt:
        sys.exit("\nStopped. Run it again to go on.")
