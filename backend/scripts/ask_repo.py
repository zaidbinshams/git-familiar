"""Ask a question about an indexed repo. Run from backend/:

    .venv/bin/python -m scripts.ask_repo owner/name "where does login happen?"

Index the repo first, with index_repo. This uses the real Gemini API.
"""

import asyncio
import sys

from app.config import settings
from app.providers import create_chat, create_embedder
from app.storage import open_storage
from core.answers.loop import Answerer
from core.ingest.errors import IngestError
from core.ingest.github import parse_repo_url
from core.providers.base import ProviderError
from core.search import ChunkIndex
from core.storage import StorageError


async def main(url: str, question: str) -> None:
    storage = open_storage(settings)
    embedder = create_embedder(settings)
    saved = storage.find_repo(parse_repo_url(url), embedder.model)
    if not (saved and saved.is_ready):
        sys.exit("Index this repo first, with scripts.index_repo.")

    answerer = Answerer(embedder, create_chat(settings))
    answer = await answerer.answer(question, ChunkIndex(storage.load_vectors(saved.id)))

    print(answer.status)
    for claim in answer.claims:
        print(f"\n{claim.text}")
        for source in claim.citations:
            print(f"    {source.path}:{source.start_line}-{source.end_line}")
    if not answer.claims:
        print("\nThe closest code was:")
        for source in answer.searched[:3]:
            print(f"    {source.path}:{source.start_line}-{source.end_line}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        asyncio.run(main(sys.argv[1], sys.argv[2]))
    except (IngestError, ProviderError, StorageError) as error:
        sys.exit(f"{type(error).__name__}: {error}")
