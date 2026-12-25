"""Show which chunks are closest to a question. Run from backend/:

    .venv/bin/python -m scripts.search_repo owner/name "where does login happen?"

The repo needs vectors first, from embed_repo. This costs one Gemini request.
"""

import asyncio
import sys

from app.config import settings
from app.providers import create_embedder
from app.storage import open_storage
from core.ingest.errors import IngestError
from core.ingest.github import parse_repo_url
from core.providers.base import ProviderError
from core.search import ChunkIndex
from core.storage import StorageError


async def main(url: str, question: str) -> None:
    storage = open_storage(settings)
    saved = storage.find_repo(parse_repo_url(url))
    embedder = create_embedder(settings)
    is_usable = saved and saved.is_ready and saved.embedding_model == embedder.model
    if not is_usable:
        sys.exit("Index this repo first, with scripts.save_repo and scripts.embed_repo.")

    index = ChunkIndex(storage.load_vectors(saved.id))
    vector = await embedder.embed_question(question)

    for result in index.search(vector, count=5):
        chunk = result.stored.chunk
        print(f"{result.score:.3f}  {chunk.path}:{chunk.start_line}-{chunk.end_line}")
        print(f"       {chunk.text.strip().splitlines()[0][:90]}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        asyncio.run(main(sys.argv[1], sys.argv[2]))
    except (IngestError, ProviderError, StorageError) as error:
        sys.exit(f"{type(error).__name__}: {error}")
