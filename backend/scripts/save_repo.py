"""Download a repo, split it into chunks and save it. Run from backend/:

    .venv/bin/python -m scripts.save_repo https://github.com/owner/name

Uses the database from backend/.env, or backend/local.db. Add the vectors with embed_repo.
"""

import asyncio
import sys
import time

from app.config import settings
from app.storage import open_storage
from core.chunking import split_file
from core.ingest.archive import read_archive
from core.ingest.errors import IngestError
from core.ingest.github import download_repo, parse_repo_url
from core.providers.gemini import GeminiEmbedder
from core.settings import ChunkSize, Limits
from core.storage import StorageError


def main(url: str) -> None:
    limits = Limits()
    storage = open_storage(settings)
    repo = parse_repo_url(url)

    old = storage.find_repo(repo)
    print(f"Saved before: {f'commit {old.commit[:7]}' if old else 'no'}")

    download = asyncio.run(download_repo(repo, limits))
    files = read_archive(download.archive, limits)
    chunks = [chunk for file in files.kept for chunk in split_file(file, ChunkSize())]

    started = time.monotonic()
    new = storage.save_repo(
        download.repo, download.commit, files, chunks, GeminiEmbedder.model
    )
    seconds = time.monotonic() - started

    print(f"Saved now:    {new.repo} at commit {new.commit[:7]}, in {seconds:.1f} s")
    print(f"Files:        {new.file_count}, and skipped {sum(new.skipped.values())}")
    print(f"Chunks:       {new.chunk_count}, of which {new.embedded_count} have a vector")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        main(sys.argv[1])
    except (IngestError, StorageError) as error:
        sys.exit(f"{type(error).__name__}: {error}")
