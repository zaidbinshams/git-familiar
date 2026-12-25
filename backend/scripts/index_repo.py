"""Index a repo from the terminal. Run from backend/:

    .venv/bin/python -m scripts.index_repo https://github.com/owner/name

Uses the real Gemini API: one of about 1,000 free requests a day for every chunk. You
can stop it with Ctrl+C. The next run goes on where it stopped.
"""

import asyncio
import sys

from app.config import settings
from app.providers import create_embedder
from app.storage import open_storage
from core.indexing import Progress, index_repo
from core.ingest.errors import IngestError
from core.ingest.github import parse_repo_url
from core.providers.base import ProviderError
from core.storage import StorageError


def show(progress: Progress) -> None:
    counts = f"{progress.chunks_done} of {progress.chunks_total} chunks"
    print(f"{progress.repo}: {progress.step}", counts if progress.chunks_total else "")


async def main(url: str) -> None:
    storage = open_storage(settings)
    await index_repo(parse_repo_url(url), storage, create_embedder(settings), show)
    print("Ready to search.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        asyncio.run(main(sys.argv[1]))
    except (IngestError, ProviderError, StorageError) as error:
        sys.exit(f"{type(error).__name__}: {error}")
    except KeyboardInterrupt:
        sys.exit("\nStopped. Run it again to go on.")
